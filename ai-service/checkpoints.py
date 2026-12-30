"""Progress survives consumer death, but never a job cancellation or version change."""

import json


class Checkpoints:
    def __init__(self, db, job, sha):
        self.db, self.job, self.sha = db, job, sha

    def read(self, kind):
        rows = self.db.execute(
            "select item,payload from checkpoint where job=? and sha=? and kind=?",
            (self.job, self.sha, kind),
        )
        return {row["item"]: json.loads(row["payload"]) for row in rows}

    def save(self, kind, values):
        if not values:
            return
        with self.db:
            if not self.db.execute(
                "select id from repo where job=? for update", (self.job,)
            ).fetchone():
                raise InterruptedError
            with self.db.conn.cursor() as cursor:
                cursor.executemany(
                    """insert into checkpoint(job,sha,kind,item,payload) values(%s,%s,%s,%s,%s)
                    on conflict(job,kind,item) do update set sha=excluded.sha,payload=excluded.payload""",
                    [
                        (
                            self.job,
                            self.sha,
                            kind,
                            key,
                            json.dumps(value, allow_nan=False),
                        )
                        for key, value in values.items()
                    ],
                )
