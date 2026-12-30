"""Small loopback search latency probe for a disposable test workspace."""

from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
import base64
import io
import uuid
import zipfile

import numpy as np
from stack import call, client, url, wait


def measure(rid):
    start = perf_counter()
    result = call("search", id=rid, q="gross_total")
    assert result[0]["symbol"] == "gross_total"
    return 1000 * (perf_counter() - start)


if __name__ == "__main__":
    client.post(url + "?mode=login", json={}).raise_for_status()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("invoice.py", "def gross_total(net, tax): return net + tax")
        z.writestr("order.py", "def invoice(amount): return gross_total(amount, 1)")
    rid = call(
        "import", name=uuid.uuid4().hex, zip=base64.b64encode(buf.getvalue()).decode()
    )["id"]
    try:
        wait(rid)
        print("First search (ms)", round(measure(rid), 2))
        with ThreadPoolExecutor(max_workers=2) as pool:
            durations = list(pool.map(measure, [rid] * 30))
        print(
            "Warm search p50 p95 p99 (ms)",
            np.percentile(durations, [50, 95, 99]).round(2),
        )
    finally:
        call("delete", id=rid)
        client.close()
