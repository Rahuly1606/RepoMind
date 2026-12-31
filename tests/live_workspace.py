"""Run against full Compose with host Docker CLI, Playwright and Edge."""

import base64
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from stack import client, call, wait, url
from test_workspace import FRONT, BACK, archive


def inside(code):
    return subprocess.check_output(
        ["docker", "compose", "exec", "-T", "ai", "python", "-c", code], text=True
    ).strip()


def metric():
    return int(
        inside(
            "import projections; import httpx; print(next(line.split()[-1] for line in httpx.get('http://localhost:8000/metrics').text.splitlines() if 'cache_semantic_hits_total' in line))"
        )
    )


def run(created):
    client.post(url + "?mode=login", json={}).raise_for_status()
    tag = uuid.uuid4().hex[:8]
    rows = []
    for name, files in [("storefront", FRONT), ("orders", BACK)]:
        rid = call(
            "import",
            name=name + "-" + tag,
            zip=base64.b64encode(archive(files)).decode(),
        )["id"]
        created.append(rid)
        rows.append(wait(rid))
    refs = [dict(id=r["id"], sha=r["sha"]) for r in rows]
    group = call("save_workspace", name="Race " + tag, selections=refs)["id"]
    try:
        saved = dict(selections=refs, workspace_id=group)
        first = call("workspace", q="Which services use /orders?", **saved)
        tid = first["thread_id"]

        def reply(_):
            return client.post(
                url,
                json=dict(
                    op="workspace",
                    q="Who calls it?",
                    thread_id=tid,
                    revision=1,
                    **saved,
                ),
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            codes = sorted(pool.map(reply, [0, 1]))
        assert codes == [200, 409], codes
        resumed = call("thread", thread_id=tid, **saved)
        assert len(resumed["turns"]) == 2 and resumed["revision"] == 2
        assert resumed["turns"][-1]["result"]["resolved"] == "Who calls GET /orders?"
        print("Simultaneous replies committed once", flush=True)
    finally:
        call("remove_workspace", id=group)
    output = call("workspace", selections=refs, q="Which services use /orders?")
    assert {a["repo"] for a in output["answers"]} == set(created)
    assert all("/orders" in a["text"] for a in output["answers"])
    assert next(l for l in output["links"] if l["key"] == "GET /orders")["routes"] == [
        created
    ]
    assert all(h["repo"] in created for h in output["hits"])
    print("Cross-repo contracts and source references passed", flush=True)
    follow = call(
        "workspace",
        selections=refs,
        context=output["context"],
        q="Who calls it?",
        explain=True,
    )
    assert follow["resolved"] == "Who calls GET /orders?"
    assert any(
        "shop.ts invokes the fetch API" in claim and "L2 " in claim
        for claim in follow["claims"]
    ), follow["claims"]
    print("Generated claims", len(follow["claims"]), flush=True)
    assert (
        client.post(
            url,
            json=dict(
                op="workspace",
                selections=refs[:1],
                context=follow["context"],
                q="Who serves it?",
            ),
        ).status_code
        == 409
    )
    match = call(
        "workspace",
        selections=refs,
        q="Where do subscribers receive published notifications?",
    )
    assert match["match"] == "semantic" and match["links"][0]["key"] == "orders.created"
    print("Multi-turn context isolation and semantic match passed", flush=True)
    idx = call("overview", **refs[1])
    version = uuid.UUID(idx["version"]).hex
    count = inside(
        "from projections import cypher; print(cypher('MATCH (:Chunk {version:$version})-[r:REFERENCES]->(:Contract) RETURN count(r)',version='"
        + version
        + "')[0][0])"
    )
    assert int(count) >= 4, count
    print("Neo4j contract references", count, flush=True)
    call("search", **refs[1], q="Who calls orders?")
    before = metric()
    call("search", **refs[1], q="Find callers of orders")
    assert metric() > before
    print("Redis equivalent intent hit passed", flush=True)
    try:
        subprocess.run(["node", "tests/workspace.cjs", tag], check=True, timeout=115)
    finally:
        for group in call("workspaces"):
            if group["name"] == "Shop " + tag and set(group["members"]) == set(created):
                call("remove_workspace", id=group["id"])
    call("delete", id=created.pop())
    assert (
        client.post(
            url, json=dict(op="workspace", selections=refs, q="orders")
        ).status_code
        == 404
    )
    print("Deleted repository rejected", flush=True)


if __name__ == "__main__":
    created = []
    try:
        run(created)
    finally:
        for rid in created:
            call("delete", id=rid)
        client.close()
