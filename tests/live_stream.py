"""Requires local full Compose + intelligence overlay and both Ollama models."""

import base64
import json
import time
import uuid
import httpx
from stack import client, call, wait, url
from test_local import DATA


def trace(identifier, required):
    for attempt in range(20):
        time.sleep(0.5)
        resp = httpx.get("http://127.0.0.1:9411/api/v2/trace/" + identifier, timeout=5)
        if resp.status_code != 200:
            continue
        spans = resp.json()
        names = {s["name"] for s in spans}
        if required <= names:
            print("Trace", identifier, sorted(names), flush=True)
            assert all("subtotal" not in json.dumps(s) for s in spans)
            assert all(
                s.get("parentId") in {t["id"] for t in spans}
                for s in spans
                if "parentId" in s
            )
            return
    raise AssertionError("missing trace " + identifier)


def check(rid, import_trace):
    row = wait(rid)
    trace(import_trace, {"post /action", "api.action", "index.build"})
    request = dict(
        op="ask",
        id=rid,
        sha=row["sha"],
        q="How does subtotal combine the items?",
        topic="stream",
    )
    endpoint = url + "?mode=stream"
    assert (
        httpx.post(endpoint, headers={"X-RepoMind": "1"}, json=request).status_code
        == 401
    )
    assert client.post(endpoint, json=request | {"sha": "bad"}).status_code == 409
    start = time.monotonic()
    with client.stream("POST", endpoint, json=request) as res:
        res.raise_for_status()
        assert res.headers["content-type"].startswith("text/event-stream")
        identifier = res.headers["x-trace-id"]
        events = []
        for line in res.iter_lines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            events.append(event)
            print(
                round(time.monotonic() - start, 2),
                list(event),
                str(event.get("claim", event.get("error", "")))[:240],
                flush=True,
            )
    assert "status" in events[0] and "done" in events[-1]
    entry = events[-1]["done"]
    assert entry["answer"] == "\n".join(x["claim"] for x in events if "claim" in x)
    assert entry["hits"][0]["path"] == "pricing.py"
    assert call("history", id=rid, topic="stream") == [entry]
    trace(
        identifier,
        {"post /stream", "chat.stream", "provider.stream", "rerank.cross_encoder"},
    )
    exact = client.post(endpoint, json=request | {"q": "What does subtotal return?"})
    exact.raise_for_status()
    completed = [
        json.loads(line[6:]) for line in exact.iter_lines() if line.startswith("data: ")
    ]
    assert "returns the result of `sum(items)`" in completed[-1]["done"]["answer"]
    caller = client.post(endpoint, json=request | {"q": "Who calls subtotal?"})
    caller.raise_for_status()
    messages = [
        json.loads(line[6:])
        for line in caller.iter_lines()
        if line.startswith("data: ")
    ]
    answer = messages[-1]["done"]["answer"]
    assert "Possible callers of subtotal [" in answer and "checkout [" in answer, answer
    print("Verified caller evidence", answer)
    print("Live stream and traces passed")


if __name__ == "__main__":
    client.post(url + "?mode=login", json={}).raise_for_status()
    created = client.post(
        url,
        json=dict(
            op="import", name=uuid.uuid4().hex, zip=base64.b64encode(DATA).decode()
        ),
    )
    created.raise_for_status()
    rid = created.json()["id"]
    try:
        check(rid, created.headers["x-trace-id"])
    finally:
        call("delete", id=rid)
        client.close()
