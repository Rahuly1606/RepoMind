"""PostgreSQL transaction boundary and confirmed delivery of opaque indexing job IDs."""

import logging
import os
import time
import uuid
import telemetry
from contextlib import closing
from pathlib import Path

import pika
import psycopg
from psycopg.rows import dict_row

QUEUE = "repomind.index"
LOG = logging.getLogger("repomind")


class Store:
    def __init__(self):
        self.transactions = []
        self.conn = psycopg.connect(
            os.environ["DATABASE_URL"],
            row_factory=dict_row,
            autocommit=True,
            connect_timeout=5,
        )

    def __enter__(self):
        tx = self.conn.transaction()
        tx.__enter__()
        self.transactions.append(tx)
        return self

    def __exit__(self, *args):
        return self.transactions.pop().__exit__(*args)

    def close(self):
        self.conn.close()

    def execute(self, query, params=()):
        return self.conn.execute(query.replace("?", "%s"), params)


def migrate():
    with closing(Store()) as db, db:
        db.conn.execute("select pg_advisory_xact_lock(752031)")
        db.conn.execute(
            "create table if not exists migration(version text primary key)"
        )
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if db.execute(
                "insert into migration values(?) on conflict do nothing", (path.name,)
            ).rowcount:
                db.conn.execute(path.read_text())


def channel():
    params = pika.URLParameters(os.environ["AMQP_URL"])
    params.heartbeat = 60
    params.blocked_connection_timeout = 10
    connection = pika.BlockingConnection(params)
    ch = connection.channel()
    ch.queue_declare(queue=QUEUE + ".dead", durable=True)
    ch.queue_declare(
        queue=QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": QUEUE + ".dead",
        },
    )
    return connection, ch


def publish(stop):
    while not stop.is_set():
        try:
            connection, ch = channel()
            with closing(connection), closing(Store()) as db:
                ch.confirm_delivery()
                while not stop.wait(0.5):
                    connection.process_data_events()
                    with db:
                        rows = db.execute("""select job,traceparent from outbox where published is null
                            order by created limit 16 for update skip locked""").fetchall()
                        for row in rows:
                            ch.basic_publish(
                                "",
                                QUEUE,
                                row["job"].encode(),
                                mandatory=True,
                                properties=pika.BasicProperties(
                                    delivery_mode=2, message_id=row["job"],
                                    headers={"traceparent":row["traceparent"] or ""}
                                ),
                            )
                            db.execute(
                                "update outbox set published=now() where job=?",
                                (row["job"],),
                            )
                        db.execute(
                            "delete from outbox where published < now()-interval '1 day'"
                        )
        except Exception as error:
            LOG.warning("publisher retry %s", type(error).__name__)
            stop.wait(3)


def enqueue_due(db, interval):
    with db:
        due = db.execute(
            """select id from repo where remote<>'' and job is null and
            coalesce(next_sync,to_timestamp(updated)+make_interval(secs=>?),now()) <= now()
            order by next_sync nulls first limit 16 for update skip locked""",
            (interval,),
        ).fetchall()
        for row in due:
            db.execute(
                """update repo set job=?,state='Queued',
                next_sync=now()+make_interval(secs=>?) where id=?""",
                (uuid.uuid4().hex, interval, row["id"]),
            )
    return len(due)


def schedule(stop):
    interval = max(300, int(os.environ["SYNC_INTERVAL_SECONDS"]))
    while not stop.wait(30):
        try:
            with closing(Store()) as db:
                enqueue_due(db, interval)
        except Exception as error:
            LOG.warning("sync scheduling error %s", type(error).__name__)


def cleanup(stop):
    import projections

    while not stop.wait(3):
        try:
            with closing(Store()) as db:
                for row in db.execute(
                    "select version from retired limit 20"
                ).fetchall():
                    projections.discard(row["version"])
                    db.execute("delete from retired where version=?", (row["version"],))
        except Exception as error:
            LOG.warning("projection cleanup retry %s", type(error).__name__)


def traced_process(process,row,parent):
    with telemetry.span("index.build",parent,"repomind-worker"):
        return process(row)


def consume(process):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as executor:
        while True:
            try:
                connection, ch = channel()
                with closing(connection):
                    ch.basic_qos(prefetch_count=1)
                    for method, props, body in ch.consume(QUEUE, auto_ack=False):
                        job = body.decode()
                        with closing(Store()) as db:
                            if not db.execute(
                                "select pg_try_advisory_lock(hashtextextended(?,0)) as locked",
                                (job,),
                            ).fetchone()["locked"]:
                                connection.sleep(2)
                                ch.basic_nack(method.delivery_tag, requeue=True)
                                continue
                            row = db.execute(
                                "select * from repo where job=?", (job,)
                            ).fetchone()
                            if row:
                                task = executor.submit(traced_process,process,row,(props.headers or {}).get("traceparent",""))
                                while not task.done():
                                    connection.process_data_events(time_limit=0.5)
                                if task.result() is False:
                                    ch.basic_nack(method.delivery_tag, requeue=False)
                                    continue
                            ch.basic_ack(method.delivery_tag)
            except Exception as error:
                LOG.warning("consumer retry %s", type(error).__name__)
                time.sleep(3)
