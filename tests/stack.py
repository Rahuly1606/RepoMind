"""Integration checks against a running loopback stack. Delete only imports made here."""

import base64
import io
import time
import uuid
import zipfile
import os
import httpx

url = os.getenv("STACK_URL", "http://127.0.0.1:3001") + "/api"
client = httpx.Client(headers={"X-RepoMind": "1"}, timeout=160)
created = []


def call(op, **kw):
    result = client.post(url, json=dict(op=op, **kw))
    result.raise_for_status()
    return result.json()


def wait(rid):
    for _ in range(180):
        row = next(r for r in call("list") if r["id"] == rid)
        if not row["busy"]:
            assert row["state"] == "Ready", row["state"]
            return row
        time.sleep(1)
    raise TimeoutError("index timeout")


def check():
    for _ in range(60):
        try:
            client.post(url + "?mode=login", json={}).raise_for_status()
            break
        except httpx.HTTPError:
            time.sleep(2)
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("tax.py", "def tax(price):\n    return price*0.2\n")
        z.writestr("cart.py", "def total(price):\n    return price + tax(price)\n")
    rid = call(
        "import", name=uuid.uuid4().hex, zip=base64.b64encode(raw.getvalue()).decode()
    )["id"]
    created.append(rid)
    row = wait(rid)
    idx = call("overview", id=rid)
    assert len(idx["edges"]) == 1 and len(idx["files"]) == 2
    print(
        "Active",
        idx["version"],
        "graph",
        idx.get("neo4j"),
        "vectors",
        idx.get("qdrant"),
        flush=True,
    )
    if os.getenv("VERIFY_FULL"):
        assert idx.get("neo4j") and idx.get("qdrant")
    hits = call("search", id=rid, q="tax")
    assert hits[0]["path"] == "tax.py" and hits == call("search", id=rid, q="tax")
    impact = call("search", id=rid, q="Which callers depend on tax?")
    assert any(h["symbol"] == "total" for h in impact)
    assert (
        call("file", id=rid, q="tax.py", sha=row["sha"]).strip()
        == hits[0]["text"].strip()
    )
    assert (
        client.post(
            url, json=dict(op="file", id=rid, q="tax.py", sha="stale")
        ).status_code
        == 409
    )
    call("refresh", id=rid)
    wait(rid)
    new = call("overview", id=rid)
    assert new["version"] != idx["version"] and new["reused"] == 2
    refs = [dict(id=rid, sha=row["sha"])]
    group = call("save_workspace", name=uuid.uuid4().hex, selections=refs)["id"]
    try:
        assert any(
            w["id"] == group and w["members"] == [rid] for w in call("workspaces")
        )
        answer = call(
            "workspace", q="What does tax return?", selections=refs, workspace_id=group
        )
        assert "price * 0.2" in answer["answers"][0]["text"]
        assert answer["hits"][0]["repo"] == rid
        thread = call(
            "thread", workspace_id=group, selections=refs, thread_id=answer["thread_id"]
        )
        assert thread["turns"][0]["result"]["answers"] == answer["answers"]
        call("refresh", id=rid)
        wait(rid)
        assert call("threads", workspace_id=group, selections=refs) == []
    finally:
        call("remove_workspace", id=group)
    print("Saved workspace and current evidence passed", flush=True)
    print("ZIP, search, cache consistency and refresh passed", flush=True)
    if os.getenv("VERIFY_CHAT"):
        entry = call(
            "ask", id=rid, topic="billing", q="What calculation does tax perform?"
        )
        assert entry["hits"][0]["path"] == "tax.py" and entry["sha"] == row["sha"]
        assert "price * 0.2" in entry["answer"] and "discount" not in entry["answer"]
        assert call("history", id=rid, topic="billing") == [entry]
        call("rename", id=rid, topic="billing", q="audit")
        assert call("topics", id=rid) == ["audit"]
        call("forget", id=rid, topic="audit")
        assert call("topics", id=rid) == []
        print(
            "Conversation lifecycle passed. AST result:",
            entry["answer"][:240],
            flush=True,
        )
    if os.getenv("VERIFY_GITHUB"):
        repo = call("import", name="octocat/Hello-World", branch="master")["id"]
        created.append(repo)
        gh = wait(repo)
        assert len(gh["sha"]) == 40
        assert "Hello" in call("file", id=repo, q="README")
        print("GitHub archive", gh["sha"], flush=True)
        if os.getenv("VERIFY_HISTORY"):
            for op in ("commits", "pulls"):
                events = call(op, id=repo)
                assert events and events[0]["url"].startswith("https://github.com/")
                changes = call("diff", id=repo, q=events[0]["ref"])
                assert changes and all(
                    f["path"] and f["plus"] >= 0 and f["minus"] >= 0 for f in changes
                )
                print(op, len(events), "changed files", len(changes), flush=True)
        if os.getenv("VERIFY_WEBHOOK"):
            import hashlib, hmac, json
            from pathlib import Path

            key = next(
                s.split("=", 1)[1]
                for s in Path(".env").read_text().splitlines()
                if s.startswith("GITHUB_WEBHOOK_SECRET=")
            )
            body = json.dumps(
                {
                    "repository": {"full_name": "octocat/Hello-World"},
                    "ref": "refs/heads/master",
                }
            ).encode()
            headers = {
                "Content-Type": "application/json",
                "X-GitHub-Event": "push",
                "X-GitHub-Delivery": str(uuid.uuid4()),
                "X-Hub-Signature-256": "sha256="
                + hmac.new(key.encode(), body, hashlib.sha256).hexdigest(),
            }

            def send(raw):
                return client.post(
                    url.removesuffix("/api") + "/hooks/github",
                    headers=headers,
                    content=raw,
                )

            assert send(body + b" ").status_code == 403
            assert send(body).json() == {"queued": 1}
            assert send(body).json() == {"queued": 0}
            wait(repo)
            assert call("overview", id=repo)["reused"] > 0
            print("Signed refresh, replay and tampering checks passed", flush=True)


if __name__ == "__main__":
    try:
        check()
    finally:
        for rid in created:
            call("delete", id=rid)
            assert client.post(url, json=dict(op="overview", id=rid)).status_code == 404
        client.close()
    print("Stack checks passed")
