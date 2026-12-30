"""Short-lived workspace context. Never trust client-supplied excerpts or citations."""

import asyncio
import base64
import hashlib
import hmac
import json
import re
import time

import httpx
import numpy as np
from fastapi import HTTPException

import streaming
from indexer import embed
from telemetry import span


def scope(owner, versions):
    return hashlib.sha256(
        json.dumps([owner, sorted(versions.items())]).encode()
    ).hexdigest()


def issue(secret, owner, versions, anchor, questions):
    data = json.dumps(
        [scope(owner, versions), int(time.time()) + 1800, anchor, questions[-3:]],
        ensure_ascii=False,
    ).encode()
    body = base64.urlsafe_b64encode(data)
    return (
        body.decode()
        + "."
        + hmac.digest(secret.encode(), b"workspace:v1:" + body, "sha256").hex()
    )


def read(secret, token, owner, versions):
    if not token:
        return "", []
    try:
        body, mac = token.split(".")
        expected = hmac.digest(
            secret.encode(), b"workspace:v1:" + body.encode("ascii"), "sha256"
        ).hex()
        if not hmac.compare_digest(expected, mac):
            raise ValueError
        fingerprint, expiry, anchor, history = json.loads(
            base64.urlsafe_b64decode(body)
        )
        if expiry <= time.time() or fingerprint != scope(owner, versions):
            raise ValueError
        return anchor, history
    except (ValueError, TypeError, UnicodeError):
        raise HTTPException(
            409, "Workspace context changed or expired. Start a new conversation."
        )


def resolve_question(question, anchor):
    explicit = re.search(
        r"(?<!\w)/[\w{}:/-]+|\b[\w-]+\.[\w.-]+|\x60[^\x60]+\x60", question
    )
    reference = re.search(
        r"\b(?:it|its|that (?:route|endpoint|topic|queue|function|symbol)|this (?:route|endpoint|topic|queue|function|symbol))\b",
        question,
        re.I,
    )
    if reference and not explicit:
        if not anchor:
            raise HTTPException(
                422, "Name a single route, topic or symbol before referring to it."
            )
        return question[: reference.start()] + anchor + question[reference.end() :]
    return question


DESCRIPTIONS = {
    "HTTP": "web service API endpoint client request and server handler",
    "topic": "message event publisher and subscriber notification",
    "queue": "message queue producer and consumer delivery",
    "config": "environment variable application configuration settings",
    "table": "database SQL storage persistence table",
    "package": "shared dependency library package",
    "module": "shared dependency imported module",
}


def semantic(question, links, model):
    """Rank already verified relationships. Similarity never creates edges."""
    if not model or len(links) < 2:
        return None
    try:
        candidates = links[:24]
        texts = [
            DESCRIPTIONS.get(l["kind"], l["kind"])
            + " "
            + re.sub(r"[\W_]+", " ", l["key"])
            for l in candidates
        ]
        with span("workspace.semantic"):
            matrix = np.asarray(embed(model, [question[:500], *texts]), dtype=float)
        if (
            matrix.ndim != 2
            or len(matrix) != len(texts) + 1
            or not np.isfinite(matrix).all()
        ):
            return None
        matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1e-9)
        scores = matrix[1:] @ matrix[0]
        first, second = np.argsort(-scores)[:2]
        if scores[first] >= 0.40 and scores[first] - scores[second] >= 0.05:
            return candidates[first]
    except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError):
        return None


def cite_roles(result, match):
    """Use only verified lines that can be traced back to a numbered hit."""
    for answer in result["answers"]:
        citations = []
        for ref in match["refs"]:
            if ref["repo"] != answer["repo"]:
                continue
            for i, hit in enumerate(result["hits"], 1):
                if hit["repo"] != ref["repo"] or hit["path"] != ref["path"]:
                    continue
                lines = hit["text"].split("\n")
                offset = ref["line"] - hit["start"]
                if (
                    0 <= offset < len(lines)
                    and lines[offset].strip() == ref["text"]
                    and len(ref["text"]) <= 240
                ):
                    citations.append(
                        f"{ref['role'].capitalize()} · L{ref['line']}  {ref['text']} [{i}]"
                    )
                    break
        if citations:
            answer["text"] = "\n".join(citations)


def focus(result, question, model):
    links = result["links"]
    methods = set(re.findall(r"\b(?:GET|PUT|POST|DELETE|PATCH)\b", question))
    paths = set(re.findall(r"(?<![\w/])/[a-zA-Z0-9_{}:/-]+", question))
    explicit = [
        l
        for l in links
        if (
            l["kind"] == "HTTP"
            and l["key"].split(" ", 1)[1] in paths
            and (not methods or l["key"].split()[0] in methods)
        )
        or (
            l["kind"] != "HTTP"
            and re.search(r"(?<![\w.-])" + re.escape(l["key"]) + r"(?![\w-])", question)
        )
    ]
    symbols = {
        h["symbol"]
        for h in result["hits"]
        if h["symbol"]
        and re.fullmatch(r"[A-Za-z_]\w{0,119}", h["symbol"])
        and h["symbol"] in re.findall(r"\w+", question)
    }
    match = None
    if len(explicit) == 1:
        match = explicit[0]
        result["match"] = "literal"
    elif (
        not paths
        and not explicit
        and not symbols
        and not re.search(
            r"\b(?:no|not|never|without|except)\b|[./_]\w", question, re.I
        )
    ):
        match = semantic(question, links, model)
        if match:
            result["match"] = "semantic"
    if match:
        cite_roles(result, match)
        links.remove(match)
        links.insert(0, match)
        return match["key"]
    if len(paths) == 1 and not explicit and not methods:
        path = next(iter(paths))
        if any(path in a["text"] for a in result["answers"]):
            return path
    return (
        next(iter(symbols)) if not paths and not explicit and len(symbols) == 1 else ""
    )


ROLES = {
    "fetches": "invokes the fetch API",
    "calls": "makes an HTTP client request",
    "serves": "declares an HTTP handler",
    "publishes": "publishes an event",
    "listens": "registers a listener",
    "sends": "references a queue destination",
    "imports": "imports a dependency",
    "references": "references a SQL table",
    "reads": "reads a configuration key",
}


async def explain(question, hits, history, refs=None):
    """Revalidate all generated claims against this turn's current evidence."""
    if not hits:
        return []
    scoped = []
    labels = {}
    roles = {}
    for h in hits:
        label = labels.setdefault(h["repo"], len(labels) + 1)
        text = h["text"]
        start = h.get("start", 1)
        if refs is not None:
            lines = text.split("\n")
            selected = [
                r
                for r in refs
                if r["repo"] == h["repo"]
                and r["path"] == h["path"]
                and 0 <= r["line"] - start < len(lines)
                and lines[r["line"] - start].strip() == r["text"]
            ]
            text = selected[0]["text"] if selected else ""
            if selected:
                start = selected[0]["line"]
                roles[len(scoped) + 1] = selected[0]["role"]
        if len(text) > 280 and text[280] != "\n":
            text = text[:280].rpartition("\n")[0]
        scoped.append(
            dict(
                h,
                path=f"Repo {label} / {h['path']}",
                start=start,
                text=text[:280],
                select_contract=refs is not None,
            )
        )
    if not streaming.evidence_lines(scoped):
        return []
    parser = streaming.Claims()
    claims = []
    try:
        with span("workspace.generate"):
            async with asyncio.timeout(60):
                async for part in streaming.tokens(
                    question, scoped, [dict(q=q, answer="") for q in history]
                ):
                    for item in parser.feed(part):
                        if not isinstance(item, dict) or "line" not in item:
                            continue
                        if refs is not None:
                            if set(item) != {"line"} or type(item["line"]) != int:
                                continue
                            evidence = streaming.evidence_lines(scoped).get(
                                item["line"]
                            )
                            if not evidence:
                                continue
                            n, absolute, line = evidence
                            role = roles.get(n)
                            if role not in ROLES:
                                continue
                            if re.search(
                                r"\b(?:calls?|caller|invokes?)\b", question, re.I
                            ) and role not in ("fetches", "calls"):
                                continue
                            if (
                                re.search(
                                    r"\b(?:serves?|handles?|handler)\b", question, re.I
                                )
                                and role != "serves"
                            ):
                                continue
                            claim = f"{hits[n - 1]['path']} {ROLES[role]} [{n}]\nL{absolute}  {line}"
                            if claim not in claims:
                                claims.append(claim)
                            continue
                        claim = streaming.grounded(item, scoped, question)
                        if claim:
                            n, _, line = streaming.evidence_lines(scoped)[item["line"]]
                            symbols = {h.get("symbol") for h in hits if h.get("symbol")}
                            mentioned = symbols.intersection(
                                re.findall(r"\w+", item["answer"])
                            )
                            if any(
                                s != scoped[n - 1].get("symbol")
                                and s not in re.findall(r"\w+", line)
                                for s in mentioned
                            ):
                                continue
                        if claim and claim not in claims:
                            claims.append(claim)
                parser.finish()
    except (
        TimeoutError,
        streaming.Incomplete,
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ):
        return []
    return claims
