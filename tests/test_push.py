import hashlib
import hmac
import json
import os
import tempfile
import uuid
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

os.environ.setdefault("SERVICE_KEY", os.urandom(32).hex())
import main


class Webhook(unittest.TestCase):
    def test_replay_and_scope(self):
        secret = os.urandom(32).hex()
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(main, "DB", Path(folder) / "test.db"),
            patch.dict(os.environ, GITHUB_WEBHOOK_SECRET=secret),
        ):
            main.init()
            client = TestClient(main.app)
            with main.closing(main.connect()) as db, db:
                for branch in ("main", "dev"):
                    db.execute(
                        "insert into repo(id,owner,name,branch,remote) values(?,?,?,?,?)",
                        (branch, "owner", "a/b", branch, "a/b"),
                    )
            body = json.dumps(
                {"repository": {"full_name": "a/b"}, "ref": "refs/heads/main"}
            ).encode()
            headers = {
                "x-github-delivery": str(uuid.uuid4()),
                "x-github-event": "push",
                "x-hub-signature-256": "sha256="
                + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest(),
            }

            def post(payload):
                return client.post("/hooks/github", headers=headers, content=payload)

            self.assertEqual(post(body + b" ").status_code, 403)
            self.assertEqual(post(body).json(), {"queued": 1})
            self.assertEqual(post(body).json(), {"queued": 0})
            with main.closing(main.connect()) as db:
                self.assertEqual(
                    db.execute(
                        "select branch from repo where job is not null"
                    ).fetchone()["branch"],
                    "main",
                )
