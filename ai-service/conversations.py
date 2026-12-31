"""Owner-scoped saved workspace threads. Never persist a reusable client context."""

import json
import time
import uuid
from fastapi import HTTPException
import dialogue


def invalidate(db, rid):
    db.execute(
        "delete from workspace_thread where workspace_id in (select workspace_id from workspace_member where repo_id=?)",
        (rid,),
    )


def check(db, r, owner):
    if not db.execute(
        "select 1 from workspace where id=? and owner=?", (r.workspace_id, owner)
    ).fetchone():
        raise HTTPException(404)
    members = {
        x["repo_id"]
        for x in db.execute(
            "select repo_id from workspace_member where workspace_id=?",
            (r.workspace_id,),
        )
    }
    if members != {s.id for s in r.selections}:
        raise HTTPException(409, "Choose the saved workspace's current repositories.")


def thread(db, r, fingerprint):
    row = db.execute(
        "select id,title,revision from workspace_thread where workspace_id=? and id=? and fingerprint=?",
        (r.workspace_id, r.thread_id, fingerprint),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Conversation no longer available.")
    return dict(row)


def recent(db, tid, before=0):
    rows = db.execute(
        "select position_no,question,response from workspace_turn where thread_id=? and position_no<? order by position_no desc limit 8",
        (tid, before or 2147483647),
    ).fetchall()
    return [
        dict(
            q=x["question"], result=json.loads(x["response"]), position=x["position_no"]
        )
        for x in reversed(rows)
    ]


def context(db, r, owner, initial, secret):
    if not r.thread_id:
        if r.revision or r.context:
            raise HTTPException(409, "Start a new conversation.")
        return ""
    info = thread(db, r, dialogue.scope(owner, initial))
    if info["revision"] != r.revision:
        raise HTTPException(409, "Conversation changed. Reopen it before replying.")
    turns = recent(db, r.thread_id)
    if not turns or turns[-1]["position"] != info["revision"]:
        raise HTTPException(409, "Conversation changed. Reopen it before replying.")
    return dialogue.issue(
        secret,
        owner,
        initial,
        turns[-1]["result"]["subject"],
        [t["result"]["resolved"][:200] for t in turns],
    )


def manage(db, r, owner, initial):
    fingerprint = dialogue.scope(owner, initial)
    if r.op == "threads":
        return [
            dict(x)
            for x in db.execute(
                "select id,title,revision from workspace_thread where workspace_id=? and fingerprint=? order by updated desc,id",
                (r.workspace_id, fingerprint),
            )
        ]
    info = thread(db, r, fingerprint)
    if r.op == "thread":
        turns = recent(db, r.thread_id, r.before)
        if thread(db, r, fingerprint)["revision"] != info["revision"]:
            raise HTTPException(409, "Conversation changed. Reopen it.")
        return dict(**info, turns=turns)
    if r.op == "remove_thread":
        changed = db.execute(
            "delete from workspace_thread where id=? and revision=?",
            (r.thread_id, r.revision),
        )
    else:
        if not r.name.strip():
            raise HTTPException(422, "Enter a conversation name.")
        changed = db.execute(
            "update workspace_thread set title=? where id=? and revision=?",
            (r.name.strip(), r.thread_id, r.revision),
        )
    if not changed.rowcount:
        raise HTTPException(409, "Conversation changed.")
    return {}


def append(db, r, owner, initial, result, subject):
    fingerprint = dialogue.scope(owner, initial)
    tid = r.thread_id or uuid.uuid4().hex
    now = time.time_ns() // 1000000
    if not r.thread_id:
        db.execute(
            "insert into workspace_thread(id,workspace_id,fingerprint,title,updated) values(?,?,?,?,?)",
            (tid, r.workspace_id, fingerprint, r.q.strip()[:100], now),
        )
    if not db.execute(
        "update workspace_thread set revision=revision+1,updated=? where id=? and workspace_id=? and fingerprint=? and revision=?",
        (now, tid, r.workspace_id, fingerprint, r.revision),
    ).rowcount:
        raise HTTPException(409, "Conversation changed. Reopen it before replying.")
    stored = {k: v for k, v in result.items() if k != "context"}
    stored["subject"] = subject
    db.execute(
        "insert into workspace_turn(thread_id,position_no,question,response) values(?,?,?,?)",
        (tid, r.revision + 1, r.q, json.dumps(stored)),
    )
    result.update(thread_id=tid, revision=r.revision + 1)
