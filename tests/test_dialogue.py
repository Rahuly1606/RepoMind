import unittest
from unittest.mock import patch
from test_workspace import index
import dialogue
import workspace
import streaming
from fastapi import HTTPException


class Dialogue(unittest.TestCase):
    def test_caller_citations(self):
        from evidence import caller_answer

        idx = index(
            {
                "a.py": "def price(): return 1",
                "b.py": "from a import price as cost\ndef checkout(): return cost()",
            }
        )
        hits = [c for f in idx["files"].values() for c in f["chunks"] if c["symbol"]]
        self.assertEqual(
            caller_answer(idx, "Who calls price?", hits, 4),
            "Possible callers of price [5] include checkout [6].",
        )
        self.assertNotIn("checkout", caller_answer(idx, "Who calls price?", hits[:1]))
        self.assertIsNone(caller_answer(idx, "Who calls price conditionally?", hits))

    def test_no_invented_storage_or_fetch(self):
        hits = [
            dict(
                path="ui.ts",
                text="function checkout() { return fetch('/orders') }\nconst region=process.env.SHOP_REGION",
            )
        ]
        self.assertIsNone(
            streaming.grounded(
                dict(
                    line=1,
                    answer="checkout returns the order details fetched from the database",
                ),
                hits,
            )
        )
        self.assertIsNone(
            streaming.grounded(dict(line=2, answer="fetch('/orders')"), hits)
        )

    def test_shadowed_import_and_relative_module(self):
        idx = index(
            {
                "shop/a.py": "def price(): return 1",
                "shop/b.py": "from .a import price as cost\ndef use(cost): return cost()",
                "shop/c.py": "from .a import price as total\ndef call(): return total()",
            }
        )
        self.assertEqual(
            idx["edges"],
            [
                [
                    idx["files"]["shop/c.py"]["chunks"][-1]["id"],
                    idx["files"]["shop/a.py"]["chunks"][0]["id"],
                ]
            ],
        )

    def test_scope_and_expiry(self):
        scope = {"a": ("sha", "one"), "b": ("sha", "two")}
        token = dialogue.issue("secret", "alice", scope, "cost", ["q"] * 4)
        self.assertEqual(
            dialogue.read(
                "secret", token, "alice", dict(reversed(list(scope.items())))
            ),
            ("cost", ["q"] * 3),
        )
        for t, o, v in [
            (token, "bob", scope),
            (token + "x", "alice", scope),
            ("a.α", "alice", scope),
            (token, "alice", scope | {"b": ("sha", "new")}),
        ]:
            with self.assertRaises(HTTPException):
                dialogue.read("secret", t, o, v)
        with (
            patch.object(dialogue.time, "time", return_value=9999999999),
            self.assertRaises(HTTPException),
        ):
            dialogue.read("secret", token, "alice", scope)

    def test_resolution(self):
        self.assertEqual(
            dialogue.resolve_question("What does it return?", "price"),
            "What does price return?",
        )
        self.assertEqual(
            dialogue.resolve_question("Who handles /new?", "GET /old"),
            "Who handles /new?",
        )
        with self.assertRaises(HTTPException):
            dialogue.resolve_question("Who calls it?", "")

    def test_semantic_ambiguity(self):
        links = [dict(key="a", kind="topic"), dict(key="b", kind="topic")]
        for vectors in [
            [[1, 0], [1, 0], [1, 0]],
            [[1, 0], [0, 1], [0, -1]],
            [[1, 0], [float("nan"), 0], [0, 1]],
            [],
        ]:
            with patch.object(dialogue, "embed", return_value=vectors):
                self.assertIsNone(dialogue.semantic("events", links, "model"))

    def test_method_and_path(self):
        hits = [dict(text="@app.get('/orders')", path="app.py")]
        for answer in [
            "It handles POST /orders.",
            "It handles GET /order.",
            "It handles GET /orders.\n[1]",
        ]:
            self.assertIsNone(streaming.grounded(dict(line=1, answer=answer), hits))
        self.assertIsNotNone(
            streaming.grounded(dict(line=1, answer="Handles GET /orders."), hits)
        )

    def test_import_alias_collision(self):
        idx = index(
            {
                "one.py": "def price(): return 1",
                "two.py": "def price(): return 2",
                "app.py": "from two import price as cost\nimport two as lib\ndef order(): return cost() + lib.price()",
            }
        )
        self.assertEqual(
            idx["edges"],
            [
                [
                    idx["files"]["app.py"]["chunks"][-1]["id"],
                    idx["files"]["two.py"]["chunks"][0]["id"],
                ]
            ],
        )

    def test_route_binding(self):
        a = index({"a.ts": "fetch('/shop/42')"})
        for mapping, expected in [
            ("@app.get('/shop/{id}')", True),
            ("@app.post('/shop/{id}')", False),
            ("@app.get('/shop/{id}/items')", False),
            ("@app.get('/shop/{id}')\n@app.get('/{section}/42')", False),
        ]:
            b = index({"b.py": mapping + "\ndef serve(): pass"})
            result = workspace.analyze([("a", a), ("b", b)], "GET /shop/42", 2)
            self.assertEqual(bool(result["links"]), expected)


class Generated(unittest.IsolatedAsyncioTestCase):
    async def test_contract_line_selection(self):
        hits = [
            dict(path="a.ts", repo="a", text="setup()\nfetch('/orders')", start=9),
            dict(path="b.py", repo="b", text="@app.get('/orders')", start=1),
        ]
        refs = [
            dict(
                path="a.ts", repo="a", line=10, text="fetch('/orders')", role="fetches"
            ),
            dict(
                path="b.py", repo="b", line=1, text="@app.get('/orders')", role="serves"
            ),
        ]

        async def select(*args):
            yield '[{"line":true},{"line":2},{"line":1}]'

        with patch.object(streaming, "tokens", select):
            self.assertEqual(
                await dialogue.explain("Who calls GET /orders?", hits, [], refs),
                ["a.ts invokes the fetch API [1]\nL10  fetch('/orders')"],
            )

    async def test_no_partial_or_wrong_source(self):
        hits = [
            dict(repo="a", path="a.py", text="return x + 1"),
            dict(repo="b", path="b.py", text="return x * 2"),
        ]

        async def tokens(*args):
            yield '[{"line":1,"answer":"Multiplies by 2."},{"line":2,"answer":"Multiplies by 2."}]'

        with patch.object(streaming, "tokens", tokens):
            self.assertEqual(
                await dialogue.explain("math", hits, []),
                ["Multiplies by 2. [2]\nL1  return x * 2"],
            )

        async def incomplete(*args):
            yield '[{"line":2,"answer":"Multiplies by 2."}'

        with patch.object(streaming, "tokens", incomplete):
            self.assertEqual(await dialogue.explain("math", hits, []), [])
