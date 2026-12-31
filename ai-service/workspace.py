"""Bounded, source-backed extraction and synthesis across authorized snapshots."""

import re
from collections import defaultdict
from evidence import direct_answer, verify_hits, caller_answer
from indexer import source
import projections

# Match literal contracts only. Never resolve configuration values or execute code.
RULES = [
    (
        "HTTP",
        "serves",
        r"""(?:@(?:app|router|api)\.|(?:app|router)\.)(get|post|put|patch|delete)\s*\(\s*["'](/[\w./:{}-]*)["']""",
    ),
    (
        "HTTP",
        "serves",
        r"""@(Get|Post|Put|Patch|Delete)Mapping\s*\(\s*(?:(?:value|path)\s*=\s*)?["'](/[\w./:{}-]*)["']""",
    ),
    (
        "HTTP",
        "calls",
        r"""(?:axios|httpx|requests|http|client)\.(get|post|put|patch|delete)\s*\(\s*["'](?:https?://[\w.:-]+)?(/[\w./-]*)(?:\?[^"']*)?["']""",
    ),
    (
        "HTTP",
        "fetches",
        r"""\bfetch\s*\(\s*["'](?:https?://[\w.:-]+)?(/[\w./-]*)(?:\?[^"']*)?["']\s*\)""",
    ),
    (
        "topic",
        "publishes",
        r"""(?:kafkaTemplate\.send|producer\.send|publish|emit)\s*\(\s*["']([\w.-]+)["']""",
    ),
    (
        "topic",
        "listens",
        r"""(?:@KafkaListener\s*\(\s*topics\s*=|subscribe\s*\()\s*["']([\w.-]+)["']""",
    ),
    (
        "queue",
        "listens",
        r"""(?:@RabbitListener\s*\(\s*queues\s*=|basic_consume\s*\(\s*queue\s*=)\s*["']([\w.-]+)["']""",
    ),
    ("queue", "sends", r"""(?:sendToQueue\s*\(|routing_key\s*=)\s*["']([\w.-]+)["']"""),
    (
        "table",
        "references",
        r"""\b(?i:SELECT\s+[\w.*, ]{1,90}\s+FROM|INSERT\s+INTO|UPDATE|DELETE\s+FROM|CREATE\s+TABLE|JOIN)\s+([A-Za-z_][\w.]*)\b""",
    ),
    (
        "config",
        "reads",
        r"""(?:process\.env\.|(?:os\.getenv|System\.getenv)\(\s*["']|os\.environ\[["'])([A-Z][A-Z0-9_]{2,})\b""",
    ),
    (
        "package",
        "imports",
        r"""(?:\bfrom\s+|\brequire\(\s*|\bimport\s+)["']((?:@[\w.-]+/)?[\w.-]+)["']""",
    ),
    (
        "module",
        "imports",
        r"""^\s*(?:import|from)\s+([A-Za-z_][\w.]*)(?:\s+import\b|\s+as\b|\s*;?\s*$)""",
    ),
]
RULES = [(kind, role, re.compile(pattern)) for kind, role, pattern in RULES]


def contracts(files):
    result = []
    for path, file in files.items():
        comments = set(file.get("comments", ()))
        if file["language"] not in {
            "python",
            "typescript",
            "javascript",
            "tsx",
            "java",
            "kotlin",
            "sql",
            "go",
            "csharp",
            "ruby",
            "php",
            "rust",
        }:
            continue
        for chunk in file["chunks"]:
            for offset, line in enumerate(source(files, chunk).split("\n")):
                if (
                    chunk["start"] + offset in comments
                    or len(line) > 1500
                    or line.lstrip().startswith(("#", "//", "/*", "*", "--"))
                ):
                    continue
                for kind, role, rule in RULES:
                    for m in rule.finditer(line):
                        key = m.groups()[-1]
                        if kind == "HTTP":
                            method = "GET" if role == "fetches" else m[1].upper()
                            key = (
                                method
                                + " "
                                + re.sub(r"\{[\w]+\}|(?<=/):\w+", "{}", key)
                            )
                        if len(key) > 160 or key.startswith("."):
                            continue
                        result.append(
                            dict(
                                kind=kind,
                                role=role,
                                key=key,
                                chunk=chunk["id"],
                                line=chunk["start"] + offset,
                            )
                        )
                        if len(result) >= 3000:
                            return result
    return result


def route_matches(template, path):
    a, b = template.split("/"), path.split("/")
    return len(a) == len(b) and all(
        x == y or (x == "{}" and bool(y)) for x, y in zip(a, b)
    )


def bind_routes(groups):
    """Resolve a literal client path to one unambiguous parameterized handler."""
    templates = defaultdict(list)
    for (kind, key), refs in groups.items():
        if kind == "HTTP" and "{}" in key and any(r["role"] == "serves" for r in refs):
            method, path = key.split(" ", 1)
            templates[method, path.count("/")].append((path, refs))
    for (kind, key), refs in groups.items():
        if kind != "HTTP" or "{}" in key or any(r["role"] == "serves" for r in refs):
            continue
        method, path = key.split(" ", 1)
        candidates = templates[method, path.count("/")]
        if len(candidates) > 128:
            continue
        matches = [
            items for template, items in candidates if route_matches(template, path)
        ]
        if len(matches) == 1:
            refs.extend(r for r in matches[0] if r["role"] == "serves")


def analyze(selected, question, count):
    hits = []
    answers = []
    groups = defaultdict(list)
    targets = set(re.findall(r"(?<![\w/])/[a-zA-Z0-9_{}:/-]+", question))
    methods = set(re.findall(r"\b(?:GET|PUT|POST|DELETE|PATCH)\b", question))
    for rid, index in selected:
        chunks = {c["id"]: c for f in index["files"].values() for c in f["chunks"]}
        records = index.get("contracts")
        if records is None:
            records = contracts(index["files"])
        exact = []
        route_lines = set()
        for record in records:
            if record["kind"] != "HTTP":
                continue
            method, path = record["key"].split(" ", 1)
            if (not methods or method in methods) and any(
                route_matches(path, t) for t in targets
            ):
                route_lines.add((record["chunk"], record["line"]))
                c = chunks[record["chunk"]]
                if all(h["id"] != c["id"] for h in exact):
                    exact.append(
                        dict(
                            {k: v for k, v in c.items() if k != "vector"},
                            text=source(index["files"], c)[:3000],
                        )
                    )
                if len(exact) == 3:
                    break
        ranked = projections.retrieve(index, question, 3)
        found = verify_hits(
            index,
            (exact + [h for h in ranked if all(h["id"] != e["id"] for e in exact)])[:3],
        )
        base = len(hits)
        hits.extend(dict(h, repo=rid) for h in found)
        literal = direct_answer(question, found)
        if literal:
            names = set(re.findall(r"\b\w+\b", question))
            if (
                sum(
                    c["kind"] == "function_definition" and c["symbol"] in names
                    for f in index["files"].values()
                    for c in f["chunks"]
                )
                != 1
            ):
                literal = None
        if literal:
            literal = re.sub(
                r"\[(\d+)\]$", lambda m: "[" + str(int(m[1]) + base) + "]", literal
            )
        else:
            # Extract an exact line for each relevant source, with no model inference.
            terms = set(re.findall(r"[\w-]{3,}", question.lower())) - set(
                "how does the and are this from what which where across repositories show compare both between".split()
            )
            best = (0, "")
            for i, h in enumerate(found, base + 1):
                for n, line in enumerate(h["text"].split("\n"), h["start"]):
                    score = len(terms.intersection(re.findall(r"[\w-]+", line.lower())))
                    if targets:
                        score = 10 if (h["id"], n) in route_lines else 0
                    if score > best[0] and len(line) <= 240:
                        best = (score, f"L{n}  {line.strip()} [{i}]")
            literal = best[1] or "No verified matching line."
        answers.append(
            dict(repo=rid, text=caller_answer(index, question, found, base) or literal)
        )
        if count == 1:
            continue
        for record in records:
            c = chunks[record["chunk"]]
            group = groups[record["kind"], record["key"]]
            if any(x["repo"] == rid and x["role"] == record["role"] for x in group):
                continue
            line = record["line"]
            if not c["start"] <= line <= c["end"]:
                raise ValueError("contract range")
            text = source(index["files"], c)
            verify_hits(index, [dict(c, text=text[:3000])])
            group.append(
                dict(
                    repo=rid,
                    path=c["path"],
                    line=line,
                    role=record["role"],
                    text=text.split("\n")[line - c["start"]].strip(),
                )
            )
    bind_routes(groups)
    links = []
    for (kind, key), refs in groups.items():
        if len({r["repo"] for r in refs}) < 2:
            continue
        if kind == "HTTP" and not (
            "serves" in {r["role"] for r in refs}
            and any(r["role"] != "serves" for r in refs)
        ):
            continue
        senders = [
            x for x in refs if x["role"] in ("calls", "fetches", "publishes", "sends")
        ]
        receivers = [x for x in refs if x["role"] in ("serves", "listens")]
        routes = sorted(
            {
                (a["repo"], b["repo"])
                for a in senders
                for b in receivers
                if a["repo"] != b["repo"]
            }
        )
        links.append(dict(kind=kind, key=key, refs=refs, routes=routes))
    terms = set(re.findall(r"\w+", question.lower()))
    links.sort(
        key=lambda l: (
            -len(terms.intersection(re.findall(r"\w+", l["key"].lower()))),
            l["kind"],
            l["key"],
        )
    )
    return dict(hits=hits, answers=answers, links=links[:30], truncated=len(links) > 30)
