import unittest
import tempfile
from pathlib import Path
from contextlib import closing
from unittest.mock import patch, MagicMock
from test_local import archive, main, build
from fastapi.testclient import TestClient
import projections
import workspace

FRONT = {
    "shop.ts": """import shared from 'shared'
function checkout() { return fetch('/orders') }
publish('orders.created')
sendToQueue('dispatch')
const region=process.env.SHOP_REGION
// fetch('/fake')
"""
}
BACK = {
    "shop.py": """@app.get('/orders')
def orders():
    return 'SELECT id FROM purchases'
subscribe('orders.created')
basic_consume(queue='dispatch')
region=os.getenv('SHOP_REGION')
@app.post('/fake')
def fake():
    return None
"""
}


def index(files):
    return build(archive(files), {}, lambda _: None)


class Graph(unittest.TestCase):
    def test_offline_cache_preserves_results(self):
        idx = index(BACK)
        idx["version"] = "offline"
        with patch.object(projections, "CACHE", None):
            expected = projections.retrieve(idx, "Who calls orders?", 3)
        cache = MagicMock()
        cache.hget.side_effect = projections.redis.ConnectionError()
        cache.pipeline.side_effect = projections.redis.ConnectionError()
        with patch.object(projections, "CACHE", cache):
            self.assertEqual(
                expected, projections.retrieve(idx, "Who calls orders?", 3)
            )

    def test_explicit_route_beats_same_named_function(self):
        result = workspace.analyze(
            [("a", index(FRONT)), ("b", index(BACK))], "Which services use /orders?", 2
        )
        self.assertTrue(all("/orders" in a["text"] for a in result["answers"]))
        self.assertEqual(result["links"][0]["routes"], [("a", "b")])
        absent = workspace.analyze(
            [("b", index(BACK))], "Which services use /order?", 1
        )
        self.assertEqual(absent["answers"][0]["text"], "No verified matching line.")

    def test_cache_skips_ambiguous_symbols(self):
        idx = index({"x.py": "def item(): pass", "y.py": "def item(): pass"})
        for q in ["Who calls item?", "Who calls missing?", "Where is item defined?"]:
            self.assertEqual(projections.canonical(idx, q), q)

    def test_shared_imports_are_not_calls(self):
        a = index({"a.js": "import pkg from 'shared'"})
        b = index({"b.ts": "const pkg = require('shared')"})
        result = workspace.analyze([("a", a), ("b", b)], "shared", 2)
        self.assertEqual(result["links"][0]["kind"], "package")
        self.assertEqual(result["links"][0]["routes"], [])

    def test_call_syntax(self):
        idx = index(
            {
                "x.py": "def validate(): pass\ndef real(): validate()\ndef fake():\n    # validate()\n    return 'validate()'"
            }
        )
        self.assertEqual(len(idx["edges"]), 1)
        self.assertEqual(idx["edges"][0][0], idx["files"]["x.py"]["chunks"][1]["id"])

    def test_contracts(self):
        a = index(FRONT)
        b = index(BACK)
        result = workspace.analyze([("a", a), ("b", b)], "orders", 2)
        self.assertEqual(
            {x["key"] for x in result["links"]},
            {"GET /orders", "dispatch", "orders.created", "SHOP_REGION"},
        )
        self.assertEqual({x["repo"] for x in result["hits"]}, {"a", "b"})
        self.assertIn("purchases", {c["key"] for c in b["contracts"]})

    def test_http_method_and_comments(self):
        a = index({"x.ts": "/*\nfetch('/fake')\n*/\naxios.post('/orders')"})
        self.assertEqual([r["key"] for r in a["contracts"]], ["POST /orders"])
        self.assertFalse(
            workspace.analyze([("a", a), ("b", index(BACK))], "orders", 2)["links"]
        )

    def test_semantic_cache(self):
        idx = index(BACK)
        idx["version"] = "one"
        fields = {}
        cache = MagicMock()
        cache.hget.side_effect = lambda k, f: fields.get((k, f))

        def save(k, f, v):
            fields[k, f] = v
            return cache

        cache.pipeline.return_value = cache
        cache.hset.side_effect = save
        with patch.object(projections, "CACHE", cache):
            a = projections.retrieve(idx, "Who calls orders?", 3)
            self.assertEqual(a, projections.retrieve(idx, "Show callers of orders", 3))
            self.assertEqual(len(fields), 1)
            for q in [
                "Who calls Orders?",
                "Who calls orders twice?",
                "Who does not call orders?",
                "What does orders return?",
            ]:
                projections.retrieve(idx, q, 3)
            self.assertEqual(len(fields), 5)
            idx["version"] = "two"
            projections.retrieve(idx, "Who calls orders?", 3)
            self.assertEqual(len(fields), 6)
            cache.hget.side_effect = lambda *_: b'{"bad":true}'
            self.assertEqual(a, projections.retrieve(idx, "Who calls orders?", 3))


class Scope(unittest.TestCase):
    def saved(self, op, owner="alex", **body):
        return self.client.post(
            "/action",
            headers={"x-owner": owner, "x-key": main.KEY},
            json=dict(op=op, **({"selections": self.refs} | body)),
        )

    def test_persisted_turns_and_revision_conflict(self):
        wid = self.saved("save_workspace", name="Billing").json()["id"]
        first = self.saved(
            "workspace", workspace_id=wid, q="What does cost return?"
        ).json()
        thread = dict(workspace_id=wid, thread_id=first["thread_id"])
        self.assertEqual(
            self.saved("threads", owner="other", workspace_id=wid).status_code, 404
        )
        self.assertEqual(
            self.saved("thread", selections=self.refs[:1], **thread).status_code, 409
        )
        main.init()
        page = self.saved("thread", **thread).json()
        self.assertNotIn("context", page["turns"][0]["result"])
        self.assertEqual(page["turns"][0]["result"]["answers"], first["answers"])
        for rev in range(1, 10):
            reply = self.saved(
                "workspace", q="What does it return?", revision=rev, **thread
            ).json()
            self.assertEqual(reply["resolved"], "What does cost return?")
        self.assertEqual(
            self.saved("workspace", q="retry", revision=1, **thread).status_code, 409
        )
        recent = self.saved("thread", **thread).json()["turns"]
        self.assertEqual([t["position"] for t in recent], list(range(3, 11)))
        self.assertEqual(
            len(self.saved("thread", before=3, **thread).json()["turns"]), 2
        )
        self.assertEqual(
            self.saved("rename_thread", name="Tax", revision=10, **thread).status_code,
            200,
        )
        self.assertEqual(
            self.saved("threads", workspace_id=wid).json()[0]["title"], "Tax"
        )
        self.assertEqual(
            self.saved("remove_thread", revision=9, **thread).status_code, 409
        )
        self.assertEqual(
            self.saved("remove_thread", revision=10, **thread).status_code, 200
        )
        with closing(main.connect()) as db:
            self.assertEqual(
                db.execute("select count(*) from workspace_turn").fetchone()[0], 0
            )

    def test_history_revocation_and_delete(self):
        wid = self.saved("save_workspace", name="Billing").json()["id"]
        first = self.saved(
            "workspace", workspace_id=wid, q="What does cost return?"
        ).json()
        with patch("conversations.recent", return_value=[]):
            conflict = self.saved(
                "workspace",
                workspace_id=wid,
                thread_id=first["thread_id"],
                revision=1,
                q="What does it return?",
            )
            self.assertEqual(conflict.status_code, 409)
        with closing(main.connect()) as db, db:
            db.execute(
                "update repo set remote='example/shop',snapshot=json_set(snapshot,'$.requires_token',1) where id=?",
                (self.refs[0]["id"],),
            )
        with patch.object(main, "authorized_token", return_value=""):
            self.assertEqual(
                self.saved(
                    "thread", workspace_id=wid, thread_id=first["thread_id"]
                ).status_code,
                403,
            )
        self.saved("delete", id=self.refs[0]["id"])
        with closing(main.connect()) as db:
            self.assertEqual(
                db.execute("select count(*) from workspace_turn").fetchone()[0], 0
            )

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = patch.object(main, "DB", Path(tmp.name) / "ws.db")
        p.start()
        self.addCleanup(p.stop)
        main.init()
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.refs = []
        for i in [1, 2]:
            data = archive({"same.py": f"def cost(price): return price * {i}\n"})
            with closing(main.connect()) as db, db:
                rid = main.execute(
                    db,
                    main.Request(
                        op="import",
                        name=f"shop{i}",
                        zip=main.base64.b64encode(data).decode(),
                    ),
                    "alex",
                )["id"]
            with closing(main.connect()) as db:
                main.process(
                    db.execute("select * from repo where id=?", (rid,)).fetchone()
                )
                self.refs.append(dict(id=rid, sha=main.digest(data)))

    def post(self, refs):
        return self.client.post(
            "/action",
            headers={"x-owner": "alex", "x-key": main.KEY},
            json=dict(op="workspace", q="What does cost return?", selections=refs),
        )

    def test_scope(self):
        a, b = self.refs
        result = self.post(self.refs).json()
        for n, item in enumerate(result["answers"], 1):
            self.assertIn(f"price * {n}", item["text"])
            self.assertIn(f"[{n}]", item["text"])
            self.assertEqual(item["repo"], self.refs[n - 1]["id"])
        for refs, code in [
            ([], 422),
            ([a, a], 422),
            ([a] * 7, 422),
            ([a, b | dict(sha="bad")], 409),
            ([a, b | dict(id="missing")], 404),
        ]:
            self.assertEqual(self.post(refs).status_code, code)
        with closing(main.connect()) as db, db:
            db.execute("update repo set owner='someone' where id=?", (b["id"],))
        self.assertEqual(self.post(self.refs).status_code, 404)

    def test_multiturn_and_reindex(self):
        first = self.post(self.refs).json()

        def ask(context, q):
            return self.client.post(
                "/action",
                headers={"x-owner": "alex", "x-key": main.KEY},
                json=dict(op="workspace", q=q, selections=self.refs, context=context),
            )

        second = ask(first["context"], "What does it return?").json()
        self.assertEqual(second["resolved"], "What does cost return?")
        self.assertEqual(second["answers"], first["answers"])
        third = ask(second["context"], "Where is that function defined?").json()
        self.assertEqual(third["resolved"], "Where is cost defined?")
        with closing(main.connect()) as db, db:
            db.execute("update repo set snapshot=json_set(snapshot,'$.version','next')")
        self.assertEqual(ask(third["context"], "Who calls it?").status_code, 409)

    def test_saved_workspace(self):
        def send(op, owner="alex", **data):
            return self.client.post(
                "/action",
                headers={"x-key": main.KEY, "x-owner": owner},
                json=dict(op=op, **data),
            )

        a, b = self.refs
        bad = send("save_workspace", name="Shop", selections=[a, b | dict(sha="stale")])
        self.assertEqual(bad.status_code, 409)
        self.assertEqual(send("workspaces").json(), [])
        wid = send("save_workspace", name=" Shop ", selections=self.refs).json()["id"]
        self.assertEqual(
            send("save_workspace", name="Shop", selections=self.refs).status_code, 409
        )
        self.assertEqual(send("workspaces", "other").json(), [])
        self.assertEqual(send("remove_workspace", "other", id=wid).status_code, 404)
        self.assertEqual(
            send(
                "save_workspace", "other", name="Other", selections=self.refs
            ).status_code,
            409,
        )
        self.assertEqual(send("delete", id=a["id"]).status_code, 200)
        self.assertEqual(
            send("workspaces").json(), [dict(id=wid, name="Shop", members=[b["id"]])]
        )
        self.assertEqual(send("remove_workspace", id=wid).status_code, 200)
        self.assertEqual(send("workspaces").json(), [])
        self.assertEqual(self.post([b]).status_code, 200)

    def test_replaced_during_search(self):
        original = workspace.analyze

        def change(*args):
            result = original(*args)
            with closing(main.connect()) as db, db:
                db.execute(
                    "update repo set snapshot=json_set(snapshot,'$.version','replacement')"
                )
            return result

        with patch.object(workspace, "analyze", change):
            self.assertEqual(self.post(self.refs).status_code, 409)

    def test_private_revocation_blocks_entire_result(self):
        with closing(main.connect()) as db, db:
            db.execute(
                "update repo set remote='example/shop',snapshot=json_set(snapshot,'$.requires_token',1) where id=?",
                (self.refs[1]["id"],),
            )
        with patch.object(main, "authorized_token", return_value=""):
            result = self.post(self.refs)
            self.assertEqual(result.status_code, 403)
            self.assertNotIn("price", result.text)
