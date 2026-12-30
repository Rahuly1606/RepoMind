import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing
from fastapi.testclient import TestClient

os.environ.setdefault("SERVICE_KEY", os.urandom(24).hex())
import main
import rerank
import streaming
from test_local import DATA


class Decoder(unittest.TestCase):
    def test_no_cross_line_support(self):
        hit = dict(
            path="sum.py",
            text="def price(value: int):\n    extra = value + 3\n    return value * 3",
        )
        for answer in [
            "Adds 3.",
            "Returns an integer.",
            "Returns \x60extra\x60.",
            "Returns \x60val\x60.",
        ]:
            self.assertIsNone(streaming.grounded(dict(line=3, answer=answer), [hit]))
        self.assertIsNotNone(
            streaming.grounded(dict(line=3, answer="Multiplies by 3."), [hit])
        )

    def test_declaration_cannot_prove_behavior(self):
        hit = dict(path="a.py", text="def subtotal(items):\n    return sum(items)")
        claim = dict(line=1, answer="Subtotal combines the items.")
        self.assertIsNone(
            streaming.grounded(claim, [hit], "How does subtotal combine the items?")
        )
        self.assertIsNotNone(
            streaming.grounded(
                dict(line=1, answer="Defines subtotal."),
                [hit],
                "Where is subtotal defined?",
            )
        )

    def test_complete_lines_only(self):
        hit = dict(path="a.py", text="def f():\n" + "x" * 500, start=10)
        self.assertEqual(streaming.evidence_lines([hit]), {1: (1, 10, "def f():")})
        self.assertEqual(streaming.evidence_lines([hit | dict(path="x" * 7000)]), {})

    def test_literal_call(self):
        hit = dict(
            path="a.py",
            text="def f(items): return sum(items)",
            symbol="f",
            kind="function_definition",
        )
        answer = streaming.direct_answer("What does f return?", [hit])
        self.assertIn("sum(items)", answer)
        for expr in ["sum(other)", "sum(items, 1)", "sum(items) if items else None"]:
            self.assertIsNone(
                streaming.direct_answer(
                    "What does f return?",
                    [hit | dict(text="def f(items): return " + expr)],
                )
            )

    def test_line_selection(self):
        hits = [dict(path="a.py", text="\nreturn points * 10", start=21)]
        self.assertEqual(
            streaming.grounded({"line": 1, "answer": "Multiplies by 10."}, hits),
            "Multiplies by 10. [1]\nL22  return points * 10",
        )
        for bad in [0, -1, True, None, 1.0, "1", 2]:
            self.assertIsNone(
                streaming.grounded({"line": bad, "answer": "Returns."}, hits)
            )
        for claim in ["Adds 1.", "A discount of 10%.", "No. [123456]"]:
            self.assertIsNone(streaming.grounded({"line": 1, "answer": claim}, hits))

    def test_fragmentation(self):
        obj = dict(answer='α [] "OK" 🙂', source=1, quote="return a")
        decoder = streaming.Claims()
        results = [
            item for char in json.dumps([obj, obj]) for item in decoder.feed(char)
        ]
        decoder.finish()
        self.assertEqual(results, [obj, obj])

    def test_invalid(self):
        for raw in ["", "[", "[{},]", "[{}] extra", "[{},{},{},{}]", "x" * 17000]:
            parser = streaming.Claims()
            with self.assertRaises(streaming.Incomplete):
                list(parser.feed(raw))
                parser.finish()

    def test_bad_claims(self):
        hits = [dict(path="a.py", text="return a + b")]
        good = dict(answer="Adds a and b.", source=1, quote="return a + b")
        self.assertEqual(streaming.grounded(good, hits), "Adds a and b. [1]")
        for override in [
            dict(quote="not found"),
            dict(source=True),
            dict(source=9),
            dict(answer="It applies 50% off"),
            dict(answer="Runs [2]"),
            dict(answer="Uses a string."),
        ]:
            self.assertIsNone(streaming.grounded(good | override, hits))

    def test_reranking_fallback(self):
        items = [dict(id="x"), dict(id="y")]
        with (
            patch.object(rerank, "DIR", "offline"),
            patch.object(rerank, "scores", side_effect=RuntimeError),
        ):
            self.assertEqual(rerank.order("q", items, set()), items)

    def test_reranking_and_exact(self):
        items = [dict(id="x"), dict(id="y")]
        with (
            patch.object(rerank, "DIR", "enabled"),
            patch.object(rerank, "scores", return_value=rerank.np.array([0, 5])),
        ):
            self.assertEqual(rerank.order("q", items, set()), items[::-1])
            self.assertEqual(rerank.order("q", items, {"x"}), items)


class Stream(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        p = patch.object(main, "DB", Path(folder.name) / "repos.db")
        p.start()
        self.addCleanup(p.stop)
        main.init()
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.headers = {"x-key": main.KEY, "x-owner": "alex"}
        item = self.client.post(
            "/action",
            headers=self.headers,
            json=dict(
                op="import", name="shop", zip=main.base64.b64encode(DATA).decode()
            ),
        ).json()
        with closing(main.connect()) as db:
            main.process(db.execute("select * from repo").fetchone())
            self.body = dict(
                id=item["id"],
                op="ask",
                q="subtotal",
                sha=db.execute("select sha from repo").fetchone()["sha"],
            )

    def post(self, **kwargs):
        return self.client.post(
            "/stream", headers=self.headers, json=self.body | kwargs
        )

    def test_scope(self):
        self.assertEqual(self.post(q=" ").status_code, 422)
        self.assertEqual(self.post(op="delete").status_code, 422)
        self.assertEqual(self.post(sha="stale").status_code, 409)
        self.headers["x-owner"] = "other"
        self.assertEqual(self.post().status_code, 404)
        self.headers["x-key"] = "invalid"
        self.assertEqual(self.post().status_code, 403)

    def test_persistence(self):
        async def chunks(*_):
            yield '[{"source":1,"answer":"Sums the items.",'
            yield '"quote":"return sum(items)"}]'

        with patch.object(streaming, "tokens", chunks):
            data = self.post().text
        self.assertIn('"claim": "Sums the items. [1]"', data)
        self.assertIn('"done":', data)
        with closing(main.connect()) as db:
            self.assertEqual(db.execute("select count(*) from chat").fetchone()[0], 1)

    def test_deleted_or_replaced_during_generation(self):
        async def late(*_):
            with closing(main.connect()) as db, db:
                db.execute("update repo set sha='new'")
            yield "[]"

        with patch.object(streaming, "tokens", late):
            self.assertIn("Snapshot or conversation changed", self.post().text)
        with closing(main.connect()) as db:
            self.assertEqual(db.execute("select count(*) from chat").fetchone()[0], 0)

    def test_partial_never_persisted(self):
        async def partial(*_):
            yield '[{"source":1,"answer":"bad text"'

        with patch.object(streaming, "tokens", partial):
            response = self.post().text
        self.assertIn('"error"', response)
        self.assertNotIn("bad text", response)
        with closing(main.connect()) as db:
            self.assertEqual(db.execute("select count(*) from chat").fetchone()[0], 0)


class Cancellation(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_cancel_is_owner_scoped(self):
        key = ("alex", "repo", "intent")

        async def waiting(*_):
            await asyncio.sleep(10)
            yield "[]"

        with patch.object(streaming, "tokens", waiting):
            gen = streaming.events(
                lambda: ([{"text": "return 4", "path": "a.py"}], [], "x", "v", 0),
                lambda *_: self.fail("saved"),
                "hi",
                "",
                key,
            )
            await anext(gen)
            await anext(gen)
            self.assertFalse(streaming.cancel(("other", "repo", "intent"))["cancelled"])
            self.assertTrue(streaming.cancel(key)["cancelled"])
            await asyncio.sleep(0.01)
            self.assertIn("stopped", await anext(gen))
            await gen.aclose()
            self.assertFalse(streaming.cancel(key)["cancelled"])

    async def test_abort(self):
        cancelled = asyncio.Event()

        async def waiting(*_):
            try:
                yield "["
                await asyncio.sleep(20)
            finally:
                cancelled.set()

        with patch.object(streaming, "tokens", waiting):
            gen = streaming.events(
                lambda: ([{"text": "return 4", "path": "a.py"}], [], "x", "v", 0),
                lambda *_: self.fail("saved"),
                "hi",
                "",
            )
            await anext(gen)
            await anext(gen)
            await gen.aclose()
            await asyncio.wait_for(cancelled.wait(), 1)
