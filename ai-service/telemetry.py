"""Small Zipkin v2 exporter. Only fixed operation names and timings leave this process."""

import contextlib
import contextvars
import os
import queue
import re
import secrets
import threading
import time
import httpx

URL = os.getenv("ZIPKIN_URL")
STATE = contextvars.ContextVar("span", default=None)
QUEUE = queue.Queue(maxsize=512)
LOCK = threading.Lock()
_exporter = None


def export():
    with httpx.Client(timeout=2, trust_env=False) as client:
        while True:
            batch = [QUEUE.get()]
            try:
                while len(batch) < 32:
                    batch.append(QUEUE.get_nowait())
            except queue.Empty:
                pass
            try:
                client.post(URL, json=batch)
            except httpx.HTTPError:
                pass


def enqueue(data):
    global _exporter
    with LOCK:
        if not _exporter or not _exporter.is_alive():
            _exporter = threading.Thread(target=export, daemon=True)
            _exporter.start()
    try:
        QUEUE.put_nowait(data)
    except queue.Full:
        pass


def header():
    context = STATE.get()
    return "00-" + context[0] + "-" + context[1] + "-01" if context else ""


@contextlib.contextmanager
def span(name, parent=None, service="repomind-ai"):
    if not URL:
        yield
        return
    active = STATE.get()
    if parent is not None:
        match = re.fullmatch("00-([0-9a-f]{32})-([0-9a-f]{16})-01", parent)
        active = (
            match.groups()
            if match and all(int(x, 16) for x in match.groups())
            else None
        )
    trace = active[0] if active else secrets.token_hex(16)
    current = secrets.token_hex(8)
    data = dict(
        traceId=trace,
        id=current,
        name=name,
        timestamp=time.time_ns() // 1000,
        localEndpoint=dict(serviceName=service),
    )
    if active:
        data["parentId"] = active[1]
    token = STATE.set((trace, current))
    start = time.monotonic_ns()
    try:
        yield
    except BaseException:
        data["tags"] = {"error": "operation interrupted"}
        raise
    finally:
        STATE.reset(token)
        data["duration"] = max(1, (time.monotonic_ns() - start) // 1000)
        enqueue(data)
