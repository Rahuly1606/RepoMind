import io
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

os.environ["SERVICE_KEY"] = os.urandom(20).hex()
import main
from indexer import build, scan, search


def archive(entries):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, code in entries.items():
            z.writestr(name, code)
    return data.getvalue()


DATA = archive(
    {
        "pricing.py": "def subtotal(items):\n    return sum(items)\n",
        "api.py": "def checkout(items):\n    return subtotal(items)",
        ".env": "TOKEN=123",
        "vendor/ignore.py": "x",
        "foo.bin": "\x00",
        ".repomindignore": "hidden.*",
        "hidden.py": "pass",
    }
)


class Tests(unittest.TestCase):
    def test_scan(self):
        self.assertEqual(set(scan(DATA)[0]), {"pricing.py", "api.py"})
        for path in ("../bad", "/root", "C:/file", "x/../y"):
            with self.assertRaises(ValueError):
                scan(archive({path: "evil"}))

    def test_index(self):
        idx = build(DATA, {}, lambda s: None)
        self.assertEqual(len(idx["edges"]), 1)
        top = search(idx, "subtotal")[0]
        self.assertEqual((top["path"], top["start"], top["end"]), ("pricing.py", 1, 2))
        self.assertEqual(build(DATA, idx["files"], lambda s: None)["reused"], 2)

    def test_languages(self):
        for ext, code in dict(
            java="class Car {}",
            ts="function run() {}",
            js="function run() {}",
            tsx="function App(){return <p/>}",
            jsx="function App(){return <p/>}",
        ).items():
            self.assertTrue(
                main.build(archive({"a." + ext: code}), {}, print)["files"]["a." + ext][
                    "chunks"
                ][0]["symbol"]
            )

    def test_bounded_impact(self):
        data = archive(
            {
                "chain.py": "def root(): return 1\ndef direct(): return root()\ndef indirect(): return direct()\ndef far(): return indirect()"
            }
        )
        idx = build(data, {}, lambda _: None)
        found = [h["symbol"] for h in search(idx, "impact of root?")]
        self.assertIn("direct", found)
        self.assertIn("indirect", found)
        self.assertNotIn("far", found)

    def test_isolation(self):
        with tempfile.TemporaryDirectory() as path:
            main.DB = Path(path) / "test.db"
            main.init()
            client = TestClient(main.app)

            def post(op, owner="A", **kw):
                return client.post(
                    "/action",
                    headers={"x-owner": owner, "x-key": main.KEY},
                    json=dict(op=op, **kw),
                )

            rid = post(
                "import", name="shop", zip=main.base64.b64encode(DATA).decode()
            ).json()["id"]

            def row():
                with main.closing(main.connect()) as db:
                    return db.execute("select * from repo").fetchone()

            first = row()
            post("cancel", id=rid)
            main.process(first)
            self.assertIsNone(row()["sha"])
            post("refresh", id=rid)
            main.process(row())
            self.assertEqual(post("list").json()[0]["state"], "Ready")
            for op in (
                "file",
                "search",
                "delete",
                "overview",
                "ask",
                "refresh",
                "history",
            ):
                self.assertEqual(post(op, "B", id=rid).status_code, 404)
            self.assertEqual(
                post("file", id=rid, q="pricing.py").json().splitlines()[0],
                "def subtotal(items):",
            )
            post("refresh", id=rid)
            main.process(dict(row(), archive=b"invalid"))
            self.assertTrue(row()["state"].startswith("Failed"))
            self.assertEqual(
                post("search", id=rid, q="checkout").json()[0]["path"], "api.py"
            )
            post("delete", id=rid)
            self.assertIsNone(row())
