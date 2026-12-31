"""Conservative source checks. These checks cannot prove arbitrary prose."""

import re
import ast
import textwrap
from indexer import source, digest

REJECT = "Could not validate model references. Inspect the source excerpts below."


def caller_answer(index, question, hits, offset=0):
    """Summarize only edges whose two endpoints are present in the evidence."""
    match = re.fullmatch(
        r"(?i:who calls|what calls|find callers of|show callers of|callers of)\s+\x60?([A-Za-z_]\w*)\x60?\??",
        question.strip(),
    )
    if not match:
        return None
    name = match[1]
    declarations = [
        c["id"]
        for file in index["files"].values()
        for c in file["chunks"]
        if c["symbol"] == name
    ]
    if len(declarations) > 1:
        return (
            "Multiple declarations match this symbol. Specify the file to disambiguate."
        )
    if not declarations:
        return "No exact declaration found in this snapshot."
    target = declarations[0]
    references = {h["id"]: i for i, h in enumerate(hits, offset + 1)}
    if target not in references:
        return "Insufficient verified caller evidence."
    incoming = {src for src, dst in index["edges"] if dst == target}
    callers = [
        f"{h['symbol']} [{references[h['id']]}]"
        for h in hits
        if h["id"] in incoming and re.fullmatch(r"[A-Za-z_]\w*", h["symbol"])
    ]
    if not callers:
        return f"No caller of {name} [{references[target]}] was verified in the retrieved excerpts."
    return (
        f"Possible callers of {name} [{references[target]}] include "
        + ", ".join(callers)
        + "."
    )


def direct_answer(question, hits):
    """Report a literal Python calculation only for unambiguous single-return bodies."""
    if not re.search(
        r"\b(calculat\w*|comput\w*|returns?|formula|expression|math)\b", question, re.I
    ):
        return None
    if re.search(r"\b(why|change|impact|interview|would|should|not)\b", question, re.I):
        return None
    names = set(re.findall(r"\b\w+\b", question))
    matched = [
        (i, h)
        for i, h in enumerate(hits, 1)
        if h.get("symbol") in names
        and h["path"].endswith(".py")
        and h.get("kind") == "function_definition"
    ]
    if len(matched) != 1:
        return None
    i, h = matched[0]
    try:
        module = ast.parse(textwrap.dedent(h["text"]))
    except (SyntaxError, ValueError, RecursionError):
        return None
    if not module.body or not isinstance(module.body[0], ast.FunctionDef):
        return None
    fn = module.body[0]
    if (
        fn.name != h["symbol"]
        or fn.decorator_list
        or len(fn.body) != 1
        or not isinstance(fn.body[0], ast.Return)
    ):
        return None
    expr = fn.body[0].value
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Name)
        and expr.func.id in {"sum", "min", "max", "len", "all", "any"}
        and not expr.keywords
        and len(expr.args) == 1
        and isinstance(expr.args[0], ast.Name)
        and expr.args[0].id
        in {a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs}
    ):
        # Report syntax only. Even a familiar name such as sum may be shadowed.
        return f"`{fn.name}` returns the result of `{ast.unparse(expr)}`. [{i}]"
    allowed = (
        ast.Name,
        ast.Load,
        ast.Constant,
        ast.BinOp,
        ast.UnaryOp,
        ast.Add,
        ast.Sub,
        ast.Mult,
        ast.Div,
        ast.Mod,
        ast.USub,
        ast.UAdd,
        ast.FloorDiv,
        ast.Pow,
    )
    if not isinstance(expr, ast.BinOp) or any(
        not isinstance(n, allowed) for n in ast.walk(expr)
    ):
        return None
    if any(
        isinstance(n, ast.Constant) and type(n.value) not in (int, float)
        for n in ast.walk(expr)
    ):
        return None
    return f"The return expression in `{fn.name}` is `{ast.unparse(expr)}`. [{i}]"


def verify_hits(index, hits):
    files = index["files"]
    for hit in hits:
        path = hit["path"]
        if (
            path not in files
            or not 1 <= hit["start"] <= hit["end"] <= files[path]["lines"]
        ):
            raise ValueError("invalid evidence range")
        text = source(files, hit)
        if (
            hit["text"] != text[:3000]
            or hit["id"] != digest(f"{path}:{hit['start']}:{text}".encode())[:24]
        ):
            raise ValueError("evidence changed")
    return hits


def validate(result, hits, selected=None):
    raw_refs = re.findall(r"\[(\d+)\]", result)
    if any(len(n) > 5 for n in raw_refs):
        return REJECT
    refs = [int(n) for n in raw_refs]
    if not refs or any(not 1 <= i <= len(hits) for i in refs):
        return REJECT
    if selected is not None and (type(selected) is not int or selected not in refs):
        return REJECT
    text = "\n".join(
        hits[i - 1]["path"] + "\n" + hits[i - 1]["text"][:420] for i in refs
    )
    # Reject invented literal symbols, unsupported type assertions and test outcomes.
    for literal in re.findall(r"`([A-Za-z_][\w.]*)`", result):
        if not re.search(r"(?<!\w)" + re.escape(literal) + r"(?!\w)", text):
            return REJECT
    for verb, operator in {
        r"adds?|adding|sums?|summing": r"\+|\bsum\s*\(",
        r"subtracts?|subtracting": r"-",
        r"multiplies|multiply|multiplying": r"(?<!\*)\*(?!\*)",
        r"divides?|dividing": r"/",
    }.items():
        if re.search(r"\b(?:" + verb + r")\b", result, re.I) and not re.search(
            operator, text
        ):
            return REJECT
    # A partial source window cannot establish a global absence.
    if re.search(
        r"\b(?:never|does not|doesn't|cannot|can't)\s+(?:call|use|access|read|write|return)\w*\b",
        result,
        re.I,
    ):
        return REJECT
    for name in re.findall(
        r"\b(?:uses?|calls?|imports?|depends on|connects? to)\s+([A-Z][\w.]*|[a-z]+_[\w]+)",
        result,
    ):
        if name.rstrip(".").lower() not in text.lower():
            return REJECT
    if re.search(
        r"\btests? (?:have |all )?(?:passed|failed|pass|fail)\b", result, re.I
    ):
        return REJECT
    for word, pattern in {
        "string": r"\b(str|String|string)\b",
        "integer": r"\b(int|Integer|integer)\b",
        "boolean": r"\b(bool|Boolean|boolean)\b",
        "bytes": r"\b(bytes|BytesIO|bytearray)\b",
    }.items():
        if re.search(r"\b" + word + r"\b", result, re.I) and not re.search(
            pattern, text
        ):
            return REJECT
    return result


def matching_lines(hits, question):
    """Extract exact source instead of generating a claim after a failed check."""
    words = set(re.findall(r"[a-zA-Z_]\w{2,}", question.lower())) - {
        "how",
        "does",
        "the",
        "what",
        "this",
        "from",
        "are",
        "for",
        "where",
    }
    lines = []
    for n, hit in enumerate(hits, 1):
        for offset, line in enumerate(hit["text"].splitlines()):
            overlap = words.intersection(re.findall(r"\w+", line.lower()))
            if overlap and len(line) <= 220:
                lines.append(
                    (
                        len(overlap),
                        f"[{n}] {hit['path']} L{hit['start'] + offset}  {line.strip()}",
                    )
                )
    return "\n".join(s for _, s in sorted(lines, key=lambda x: -x[0])[:4])
