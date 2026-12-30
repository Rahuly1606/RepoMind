"""Run in the AI container against a disposable Compose database."""

import io
import uuid
import zipfile
from contextlib import closing
from unittest.mock import patch

from distributed import Store, enqueue_due
from checkpoints import Checkpoints
from indexer import build, digest

data = io.BytesIO()
with zipfile.ZipFile(data, "w") as archive:
    for i in range(24):
        archive.writestr(f"{i}.py", f"def item_{i}(): return {i}")
raw = data.getvalue()
uid = uuid.uuid4().hex
job = uuid.uuid4().hex
with closing(Store()) as db:
    try:
        # Seed a job while suppressing only this fixture's outbox delivery.
        with db:
            db.execute(
                "insert into repo(id,owner,name,remote,branch,job,state) values(?,?,?,'test/fixture','main',?,'Parsing')",
                (uid, uid, uid, job),
            )
            db.execute("delete from outbox where job=?", (job,))
        store = Checkpoints(db, job, digest(raw))

        def interrupt(stage):
            if stage.startswith("Embedding 16/"):
                raise InterruptedError

        with (
            patch.dict("os.environ", EMBEDDING_MODEL="fixture-model"),
            patch(
                "indexer.embed", side_effect=lambda model, texts: [[1.0] for _ in texts]
            ) as provider,
        ):
            try:
                build(raw, {}, interrupt, checkpoints=store)
            except InterruptedError:
                pass
            assert (
                len(store.read("file")) == 24
                and len(store.read("vector:fixture-model")) == 16
            )
            assert not Checkpoints(db, job, "changed").read("file")
            idx = build(raw, {}, lambda _: None, checkpoints=store)
            assert (
                idx["reused"] == 24
                and provider.call_count == 2
                and len(provider.call_args.args[1]) == 8
            )
        with db:
            db.execute("update repo set job=null,state='Ready' where id=?", (uid,))
            assert not store.read("file")
            # Roll the scheduling transaction back to avoid changing other repositories.
            with db.conn.transaction(force_rollback=True):
                enqueue_due(db, 300)
                row = db.execute("select job from repo where id=?", (uid,)).fetchone()
                assert row["job"]
                assert not enqueue_due(db, 300)
                assert db.execute(
                    "select 1 from outbox where job=?", (row["job"],)
                ).fetchone()
        print(
            "PostgreSQL file/vector resume, SHA isolation, cleanup, scheduled refresh and outbox passed"
        )
    finally:
        db.execute("delete from repo where id=?", (uid,))
