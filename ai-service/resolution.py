"""Resolve Python invocations through static imports without importing user code."""

import ast
from collections import defaultdict
from pathlib import PurePosixPath


def resolve(files, chunks):
    local = defaultdict(list)
    global_names = defaultdict(list)
    modules = defaultdict(list)
    for path in files:
        if path.endswith(".py"):
            mod = ".".join(PurePosixPath(path).with_suffix("").parts).removesuffix(
                ".__init__"
            )
            modules[mod].append(path)
    for c in chunks:
        if c["symbol"]:
            local[c["path"], c["symbol"]].append(c["id"])
            global_names[files[c["path"]]["language"], c["symbol"]].append(c["id"])
    edges = set()
    for path, file in files.items():

        def connect(c, name, target=None):
            candidates = local.get((target or path, name), [])
            if not candidates and target is None:
                candidates = global_names.get((file["language"], name), [])
            if len(candidates) == 1 and candidates[0] != c["id"]:
                edges.add((c["id"], candidates[0]))

        if file["language"] != "python":
            for c in file["chunks"]:
                for name in c["calls"]:
                    connect(c, name)
            continue
        try:
            tree = ast.parse(file["code"])
        except (ValueError, SyntaxError, RecursionError):
            continue
        aliases = defaultdict(list)
        package = path.split("/")[:-1]
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                module = node.module or ""
                if node.level:
                    if node.level > len(package):
                        continue
                    module = ".".join(
                        package[: len(package) - node.level + 1]
                        + ([module] if module else [])
                    )
                for alias in node.names:
                    aliases[alias.asname or alias.name].append((module, alias.name))
            if isinstance(node, ast.Import):
                for alias in node.names:
                    aliases[alias.asname or alias.name.split(".")[0]].append(
                        (alias.name if alias.asname else alias.name.split(".")[0], None)
                    )
        byline = {i: c for c in file["chunks"] for i in range(c["start"], c["end"] + 1)}
        # A parameter, reassignment or nested import can hide a module alias.
        # Conservatively omit such edges rather than invent a definite binding.
        shadowed = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.arg):
                shadowed.add(node.arg)
            elif isinstance(node, ast.Name) and isinstance(
                node.ctx, (ast.Store, ast.Del)
            ):
                shadowed.add(node.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)) and node.col_offset:
                shadowed.update(a.asname or a.name.split(".")[0] for a in node.names)
            elif (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and node.name in aliases
            ):
                shadowed.add(node.name)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or node.lineno not in byline:
                continue
            c = byline[node.lineno]
            parts = []
            expr = node.func
            while isinstance(expr, ast.Attribute):
                parts.append(expr.attr)
                expr = expr.value
            if not isinstance(expr, ast.Name):
                continue
            if expr.id in shadowed and expr.id not in {"self", "cls"}:
                continue
            if expr.id not in aliases:
                if not parts:
                    connect(c, expr.id)
                elif expr.id in {"self", "cls"} and len(parts) == 1:
                    connect(c, parts[0], path)
                continue
            if len(aliases[expr.id]) != 1:
                continue
            module, member = aliases[expr.id][0]
            segments = [module] + ([member] if member else []) + parts[::-1]
            if len(segments) < 2:
                continue
            mod = ".".join(segments[:-1])
            candidates = modules.get(mod, [])
            if len(candidates) == 1:
                connect(c, segments[-1], candidates[0])
    return [list(e) for e in sorted(edges)]
