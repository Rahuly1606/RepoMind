import platform
import time
import json
from pathlib import Path
import numpy as np
from indexer import build, search
from test_local import archive

paths = (
    list(Path("ai-service").glob("*.py"))
    + list(Path("backend/src/main").rglob("*.java"))
    + list(Path("frontend/app").glob("*.tsx"))
)
idx = build(archive({p.as_posix(): p.read_bytes() for p in paths}), {}, lambda _: None)
cases = {
    "def scan": "indexer.py",
    "def answer": "main.py",
    "SecurityFilterChain": "Application.java",
    "download": "page.tsx",
    "How does indexing reuse previous files": "indexer.py",
    "cancel job": "main.py",
    "authentication session": "Application.java",
    "caller impact": "page.tsx",
}
for graph in (False, True):
    times = []
    ranks = []
    for q, expected in cases.items():
        t = time.perf_counter()
        hits = search(idx, q, graph=graph)
        times.append(1000 * (time.perf_counter() - t))
        ranks.append(
            next((i for i, x in enumerate(hits, 1) if x["path"].endswith(expected)), 0)
        )
    print(
        json.dumps(
            dict(
                cpu=platform.processor(),
                files=len(paths),
                model=idx["model"],
                graph=graph,
                ranks=ranks,
                recall10=sum(bool(r) for r in ranks) / len(ranks),
                mrr=sum(1 / r for r in ranks if r) / len(ranks),
                ms=np.percentile(times, [50, 95, 99]).round(2).tolist(),
            )
        )
    )
