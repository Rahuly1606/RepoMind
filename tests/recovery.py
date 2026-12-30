"""Run only against a disposable RepoMind Compose stack with no other active jobs."""

import base64
import io
import subprocess
import time
import uuid
import zipfile
from stack import call, wait, client, url


def service(action, name):
    subprocess.run(["docker", "compose", action, name], check=True, timeout=90)


def check():
    login = client.post(url + "?mode=login", json={})
    login.raise_for_status()
    assert not any(row["busy"] for row in login.json())
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("main.py", "def greet(): return 'hello'")
    rid = None
    try:
        service("stop", "worker")
        try:
            rid = call(
                "import",
                name=uuid.uuid4().hex,
                zip=base64.b64encode(buf.getvalue()).decode(),
            )["id"]
            time.sleep(2)
            assert next(r for r in call("list") if r["id"] == rid)["state"] == "Queued"
            call("cancel", id=rid)
            call("refresh", id=rid)
            call("refresh", id=rid)
        finally:
            service("start", "worker")
        wait(rid)
        version = call("overview", id=rid)["version"]
        print(
            "worker downtime, stale delivery, duplicate refresh recovered", flush=True
        )
        service("stop", "broker")
        try:
            call("refresh", id=rid)
            assert call("file", id=rid, q="main.py").startswith("def greet")
            time.sleep(3)
        finally:
            service("start", "broker")
        wait(rid)
        assert call("overview", id=rid)["version"] != version
        print("broker downtime and outbox recovery passed", flush=True)
        service("stop", "cache")
        try:
            assert call("search", id=rid, q="greet")[0]["symbol"] == "greet"
        finally:
            service("start", "cache")
        print("Redis outage fallback passed")
    finally:
        if rid:
            call("delete", id=rid)


if __name__ == "__main__":
    check()
