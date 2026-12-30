import json
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("SERVICE_KEY", os.urandom(32).hex())
from main import answer


class References(unittest.TestCase):
    def test_calculation_is_observed_not_inferred(self):
        hit = dict(
            symbol="tax",
            path="tax.py",
            kind="function_definition",
            text="def tax(price):\n    return price*0.2",
        )
        self.assertEqual(
            answer("What calculation does tax perform?", [hit], []),
            "The return expression in `tax` is `price * 0.2`. [1]",
        )
        from evidence import direct_answer

        self.assertIsNone(direct_answer("What does tax return?", [hit, hit]))
        self.assertIsNone(
            direct_answer(
                "What does tax return?",
                [dict(hit, text="def tax(price): return helper(price)")],
            )
        )

    def test_no_matches(self):
        self.assertIn("Insufficient", answer("unknown", [], []))

    @patch.dict(os.environ, LLM_PROVIDER="ollama")
    @patch("main.httpx.post")
    def test_model_boundary(self, post):
        hits = [{"path": "calc.py", "text": "def add(a,b): return a+b"}]
        for output, expected in [
            ({"answer": "Adds arguments.", "source": 1}, "Adds arguments. [1]"),
            ({"answer": "Adds arguments. [2]", "source": 1}, "Could not validate"),
            ({"answer": "Adds arguments.", "source": 99}, "Could not validate"),
            (
                {"answer": "It takes a string of data.", "source": 1},
                "Could not validate",
            ),
            ({"answer": "Calls `missing`.", "source": 1}, "Could not validate"),
            ({"answer": "Tests passed.", "source": 1}, "Could not validate"),
            ({}, "Could not validate"),
        ]:
            post.return_value.raise_for_status.return_value.json.return_value = {
                "response": json.dumps(output)
            }
            self.assertTrue(answer("Explain add", hits, []).startswith(expected))
        prompt = post.call_args.kwargs["json"]["prompt"]
        self.assertIn("calc.py", prompt)
        self.assertIn("Explain add", prompt)
