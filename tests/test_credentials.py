import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from credentials import github_token


class ScopedTokens(unittest.TestCase):
    def test_mismatched_github_account_fails_closed(self):
        os.environ.setdefault("SERVICE_KEY", os.urandom(20).hex())
        import main

        with (
            patch("main.github_token", return_value="synthetic"),
            patch("main.httpx.get") as identity,
        ):
            identity.return_value.raise_for_status.return_value.json.return_value = {
                "id": 43
            }
            with self.assertRaises(main.HTTPException) as refused:
                main.authorized_token("gh-42")
            self.assertEqual(refused.exception.status_code, 403)
            self.assertEqual(main.authorized_token("gh-43"), "synthetic")

    def test_local_token_never_used_for_oauth(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(
                os.environ,
                APP_ENV="production",
                GITHUB_TOKEN_DIR=directory,
                GITHUB_TOKEN="local",
            ),
        ):
            path = Path(directory) / "gh-42.token"
            path.write_text("test_only")
            self.assertEqual(github_token("gh-42"), "test_only")
            for owner in ["gh-41", "../gh-42", "development", "gh-42/../gh-42"]:
                self.assertEqual(github_token(owner), "")
            path.write_text("invalid\nheader")
            with self.assertRaises(ValueError):
                github_token("gh-42")

    def test_dev_owner(self):
        with patch.dict(os.environ, APP_ENV="development", GITHUB_TOKEN="local"):
            self.assertEqual(github_token("development"), "local")
            self.assertEqual(github_token("gh-42"), "")
