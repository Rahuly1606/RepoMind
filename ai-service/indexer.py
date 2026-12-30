import fnmatch
import hashlib
import io
import os
import re
import time
import zipfile
import rerank
from collections import Counter, defaultdict
from pathlib import PurePosixPath

import httpx
import numpy as np
from rank_bm25 import BM25Plus
from tree_sitter_language_pack import get_parser

LIMIT = int(os.getenv("MAX_REPOSITORY_SIZE", 20_000_000))
LANG = dict(
    py="python",
    java="java",
    js="javascript",
    jsx="javascript",
    ts="typescript",
    tsx="tsx",
    go="go",
    rs="rust",
    c="c",
    cpp="cpp",
    cs="csharp",
    kt="kotlin",
    php="php",
    sql="sql",
    rb="ruby",
)
IGNORE = re.compile(
    r"(^|/)(node_modules|\.git|target|build|dist|vendor|\.venv|__pycache__|\.next|\.aws|\.ssh|\.env[^/]*|\.npmrc|[^/]*(credential|secret|password|private_key)[^/]*|id_rsa)(/|$)|\.(min\.\w+|key|pem|p12|zip|jar|lock|exe|class|map)$",
    re.I,
)
DEFS = re.compile(
    r"^(class|function|method|constructor|interface|struct|enum|trait)_(definition|declaration|item)$"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def scan(data, strip_root=False):
    if len(data) > LIMIT:
        raise ValueError
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        items = archive.infolist()
        if (
            len(items) > int(os.getenv("MAX_FILES", 5000))
            or sum(i.file_size for i in items) > LIMIT
        ):
            raise ValueError
        files = {}
        rules = []
        for i in items:
            path = i.filename
            if (
                path.startswith("/")
                or "\\" in path
                or ":" in path
                or ".." in path.split("/")
                or (i.external_attr >> 16) & 0o170000 == 0o120000
            ):
                raise ValueError
            if strip_root:
                path = path.partition("/")[2]
            if (
                not path
                or i.is_dir()
                or IGNORE.search(path)
                or i.file_size > int(os.getenv("MAX_FILE_SIZE", 250000))
            ):
                continue
            raw = archive.read(i)
            if b"\0" in raw or re.search(
                rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", raw
            ):
                continue
            try:
                code = raw.decode("utf-8-sig")
            except UnicodeError:
                continue
            if path.endswith(".repomindignore"):
                rules.extend(
                    x.strip()
                    for x in code.splitlines()
                    if x.strip() and not x.startswith("#")
                )
            elif code.strip() and max(map(len, code.splitlines())) <= 4000:
                if path in files:
                    raise ValueError
                files[path] = code
        if len(rules) > 200:
            raise ValueError
        return {
            p: c
            for p, c in files.items()
            if not any(
                fnmatch.fnmatch(p, r) or fnmatch.fnmatch(p, "*/" + r) for r in rules
            )
        }, len(items)


def parse(path, code):
    ext = PurePosixPath(path).suffix[1:].lower()
    lang = LANG.get(ext, ext or "text")
    lines = code.splitlines()
    boundaries = {1: ("", "file")}
    calls = defaultdict(set)
    comments = set()
    partial = False
    if ext in LANG:
        try:
            root = get_parser(lang).parse(code.encode()).root_node
            partial = root.has_error
            stack = [root]
            while stack:
                node = stack.pop()
                if "comment" in node.type:
                    comments.update(
                        range(node.start_point.row + 1, node.end_point.row + 2)
                    )
                    continue
                if node.type in {
                    "call",
                    "call_expression",
                    "method_invocation",
                    "invocation_expression",
                    "function_call_expression",
                }:
                    target = node.child_by_field_name(
                        "function"
                    ) or node.child_by_field_name("name")
                    if target and target.end_byte - target.start_byte < 256:
                        match = re.search(r"(\w+)$", target.text.decode())
                        if match:
                            calls[node.start_point.row + 1].add(match[1])
                if DEFS.match(node.type):
                    name = node.child_by_field_name("name")
                    if name:
                        boundaries[node.start_point.row + 1] = (
                            name.text.decode(),
                            node.type,
                        )
                stack.extend(node.named_children)
        except (ValueError, LookupError):
            partial = True
    else:
        for i, line in enumerate(lines, 1):
            if line.startswith("# "):
                boundaries[i] = (line[2:100], "heading")
    chunks = []
    points = sorted(boundaries) + [len(lines) + 1]
    for a, b in zip(points, points[1:]):
        symbol, kind = boundaries[a]
        for start in range(a, b, 40):
            end = min(b - 1, start + 39)
            src = "\n".join(lines[start - 1 : end])
            if src.strip():
                chunks.append(
                    dict(
                        path=path,
                        symbol=symbol,
                        kind=kind,
                        start=start,
                        end=end,
                        id=digest(f"{path}:{start}:{src}".encode())[:24],
                        calls=sorted(
                            {
                                name
                                for line in range(start, end + 1)
                                for name in calls.get(line, ())
                            }
                        ),
                    )
                )
    return dict(
        code=code,
        language=lang,
        lines=len(lines),
        partial=partial,
        chunks=chunks,
        comments=sorted(comments),
    )


def source(files, chunk):
    return "\n".join(
        files[chunk["path"]]["code"].splitlines()[chunk["start"] - 1 : chunk["end"]]
    )


def build(data, previous, progress, strip_root=False, checkpoints=None):
    start = time.monotonic()
    scanned, total = scan(data, strip_root)
    files = {}
    counts = Counter()
    saved = checkpoints.read("file") if checkpoints else {}
    batch_files = {}
    for i, (path, code) in enumerate(scanned.items()):
        if time.monotonic() - start > int(os.getenv("INDEX_TIMEOUT", 180)):
            raise TimeoutError
        if i % 20 == 0:
            progress(f"Parsing {i}/{len(scanned)}")
        old = saved.pop(path, None) or previous.get(path)
        if old and "comments" in old and old["code"] == code:
            files[path] = old
            counts["reused"] += 1
        else:
            files[path] = parse(path, code)
            batch_files[path] = files[path]
        if checkpoints and len(batch_files) >= 20:
            checkpoints.save("file", batch_files)
            batch_files.clear()
        counts[files[path]["language"]] += 1
    if checkpoints:
        checkpoints.save("file", batch_files)
    chunks = [c for f in files.values() for c in f["chunks"]]
    if not chunks or len(chunks) > 30000:
        raise ValueError
    progress("Building graph")
    from resolution import resolve
    edges=resolve(files,chunks)
    progress("Embedding")
    model = os.getenv("EMBEDDING_MODEL", "")
    if model:
        if checkpoints:
            saved_vectors = checkpoints.read("vector:" + model)
            for chunk in chunks:
                vector = saved_vectors.pop(chunk["id"], None)
                if vector is not None:
                    chunk.update(model=model, vector=vector)
        missing = [c for c in chunks if c.get("model") != model]
        for i in range(0, len(missing), 16):
            progress(f"Embedding {i}/{len(missing)}")
            batch = missing[i : i + 16]
            for c, vector in zip(
                batch,
                embed(model, [source(files, c)[:3000] for c in batch]),
                strict=True,
            ):
                c.update(model=model, vector=vector)
            if checkpoints:
                checkpoints.save(
                    "vector:" + model, {c["id"]: c["vector"] for c in batch}
                )
    from workspace import contracts

    return dict(
        contracts=contracts(files),
        files=files,
        edges=edges,
        languages=dict(Counter(f["language"] for f in files.values())),
        reused=counts["reused"],
        skipped=total - len(files),
        seconds=round(time.monotonic() - start, 3),
        model=model,
    )


def embed(model, texts):
    return (
        httpx.post(
            os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434") + "/api/embed",
            json=dict(model=model, input=texts),
            timeout=90,
        )
        .raise_for_status()
        .json()["embeddings"]
    )


def tokens(text):
    return re.findall(
        r"\w+", re.sub(r"([a-z])([A-Z])", r"\1 \2", text.replace("_", " ")).lower()
    )


def search(index, question, k=10, graph=True):
    files = index["files"]
    chunks = [c for f in files.values() for c in f["chunks"]]
    query = tokens(question)
    corpus = [tokens(c["path"] + " " + source(files, c)) for c in chunks]
    corpus = [t or [""] for t in corpus]
    scores = BM25Plus(corpus, delta=0).get_scores(query)
    fused = Counter()

    def rank(values):
        for n, i in enumerate(np.argsort(-values)[:50]):
            if values[i] > 0:
                fused[chunks[i]["id"]] += 1 / (60 + n)

    rank(scores)
    if index["model"]:
        import projections

        try:
            vector = embed(index["model"], [question])[0]
        except httpx.HTTPError:
            vector = None
        ranked = projections.dense(index, vector) if vector else []
        if ranked is not None:
            for n, chunk_id in enumerate(ranked):
                fused[chunk_id] += 1 / (60 + n)
    if index["model"] and ranked is None:
        matrix = np.array([c["vector"] for c in chunks])
        vector = np.array(vector)
        rank(
            matrix
            @ vector
            / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(vector) + 1e-9)
        )
    identifiers = set(re.findall(r"\w+", question.lower()))
    exact = {
        c["id"] for c in chunks if c["symbol"] and c["symbol"].lower() in identifiers
    }
    for key in sorted(exact):
        fused[key] += 0.1
    reverse = bool(
        identifiers.intersection(
            {
                "impact",
                "caller",
                "callers",
                "calls",
                "uses",
                "break",
                "affected",
                "dependents",
                "remove",
            }
        )
    )
    forward = bool(
        identifiers.intersection(
            {
                "flow",
                "execution",
                "invokes",
                "uses",
                "calls",
                "dependencies",
                "depends",
                "callees",
            }
        )
    )
    if graph and exact and (reverse or forward):
        import projections

        seen = set(exact)
        seeds = set(sorted(exact)[:16])
        for weight in (0.025, 0.008):
            adjacent = set()
            for a, b in projections.neighbors(index, seeds):
                if reverse and b in seeds:
                    adjacent.add(a)
                if forward and a in seeds:
                    adjacent.add(b)
            seeds = set(sorted(adjacent - seen)[:50])
            if not seeds:
                break
            for key in sorted(seeds):
                fused[key] += weight
            seen.update(seeds)
    lookup = {c["id"]: c for c in chunks}
    candidates = [
        dict(
            {x: y for x, y in lookup[id].items() if x != "vector"},
            text=source(files, lookup[id])[:3000],
        )
        for id, _ in fused.most_common(max(k, 16) if rerank.DIR else k)
        if id in lookup
    ]
    if graph and exact and (reverse or forward):
        return candidates[:k]
    return rerank.order(question, candidates, exact)[:k]
