"""Static checks. Never import project modules during validation."""

import ast
from importlib.util import resolve_name
from pathlib import Path

from .generate import MOD, identifier


def imports(node, package):
    if isinstance(node, ast.Import):
        for alias in node.names:
            yield alias.name
    if isinstance(node, ast.ImportFrom):
        stem = resolve_name("." * node.level + (node.module or ""), package)
        for alias in node.names:
            yield f"{stem}.{alias.name}"


def assignment(tree, key):
    for n in tree.body:
        if isinstance(n, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == key for t in n.targets
        ):
            return n.value
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.target.id == key:
            return n.value
    return None


def manifest(path):
    tree = ast.parse(path.read_text())
    call = assignment(tree, "module")
    if not isinstance(call, ast.Call) or ast.unparse(call.func).split(".")[-1] != "Module":
        raise ValueError("Expected module = Module(...)")
    args = {k.arg: k.value for k in call.keywords}
    for key, value in zip(("name", "router", "dependencies"), call.args):
        args[key] = value
    if "name" not in args or ast.literal_eval(args["name"]) != path.parent.name:
        raise ValueError("Manifest name mismatch")
    deps = ast.literal_eval(args["dependencies"]) if "dependencies" in args else ()
    if (
        not isinstance(deps, tuple)
        or not all(isinstance(d, str) for d in deps)
        or len(set(deps)) != len(deps)
    ):
        raise ValueError("Use a tuple of distinct literal dependencies")
    mode = assignment(tree, "storage")
    storage = ast.literal_eval(mode) if mode else None
    if storage not in (None, "store", "sql", "mongo", "redis", "none"):
        raise ValueError("Invalid storage")
    return deps, storage


def inspect_project(selected=None):
    graph = {}
    errors = []
    routes: dict[tuple[str, str], Path] = {}
    for folder in sorted(MOD.iterdir()):
        if not folder.is_dir() or folder.name.startswith(("_", ".")):
            continue
        name = folder.name
        path = folder / "module.py"
        try:
            identifier(name)
            if folder.is_symlink():
                raise ValueError("Symlink module")
            deps, storage = manifest(path)
            graph[name] = deps
        except (ValueError, SyntaxError, OSError, TypeError) as e:
            errors.append(f"{path}: {e}")
            continue
        if selected and name != selected:
            continue
        required = ["__init__.py"]
        if storage:
            if (
                not (folder / "tests/test_api.py").exists()
                or not (folder / "tests/test_service.py").exists()
            ):
                import sys

                print(f"warning: {folder}: incomplete test pair", file=sys.stderr)
            required += ["public.py", "application/service.py", "http/routes.py"]
            if storage != "none":
                required += ["application/ports.py", "infrastructure/repository.py"]
            if storage == "sql":
                required.append("infrastructure/models.py")
        for file in required:
            if not (folder / file).is_file():
                errors.append(f"{folder / file}: missing")
        methods = {}
        for src in sorted(folder.rglob("*.py")):
            try:
                tree = ast.parse(src.read_text(), filename=str(src))
                compile(tree, str(src), "exec")
            except (SyntaxError, OSError, ValueError) as e:
                errors.append(f"{src}: {e}")
                continue
            layer = src.relative_to(folder).parts[0]
            prefix = ""
            router = assignment(tree, "router")
            if isinstance(router, ast.Call):
                for kw in router.keywords:
                    if kw.arg == "prefix" and isinstance(kw.value, ast.Constant):
                        prefix = str(kw.value.value)
            for node in ast.walk(tree):
                if (
                    src.name in ("repository.py", "ports.py")
                    and isinstance(node, ast.ClassDef)
                    and node.name in ("Repository", "Adapter")
                ):
                    methods[node.name] = {
                        f.name for f in node.body if isinstance(f, ast.AsyncFunctionDef)
                    }
                if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
                    for dec in node.decorator_list:
                        if (
                            isinstance(dec, ast.Call)
                            and isinstance(dec.func, ast.Attribute)
                            and ast.unparse(dec.func.value) == "router"
                            and dec.func.attr in {"post", "get", "put", "delete", "patch"}
                            and dec.args
                            and isinstance(dec.args[0], ast.Constant)
                        ):
                            import re

                            sig = (
                                dec.func.attr,
                                re.sub(r"{[^}]+}", "{}", str(prefix) + str(dec.args[0].value)),
                            )
                            if sig in routes:
                                errors.append(
                                    f"{src}:{dec.lineno}: duplicate route {sig} in {routes[sig]}"
                                )
                            routes[sig] = src
                if not isinstance(node, (ast.ImportFrom, ast.Import)):
                    continue
                try:
                    names = list(imports(node, ".".join(src.parent.parts)))
                except ImportError as e:
                    errors.append(f"{src}:{node.lineno}: {e}")
                    continue
                for target in names:
                    parts = target.split(".")
                    reason = ""
                    if parts[0] == "modules" and len(parts) > 1 and parts[1] != name:
                        if parts[2:3] != ["public"] or parts[1] not in deps:
                            reason = "foreign module must be a declared dependency via public"
                    if layer in ("domain", "application"):
                        if (
                            parts[0]
                            in {
                                "fastapi",
                                "starlette",
                                "sqlalchemy",
                                "pymongo",
                                "redis",
                                "asyncmy",
                                "psycopg",
                            }
                            or target.startswith(
                                (
                                    "kernel.http.",
                                    "kernel.persistence.sql",
                                    "kernel.persistence.document",
                                    "kernel.db.",
                                )
                            )
                            or (
                                parts[:2] == ["modules", name]
                                and parts[2:3] in (["http"], ["infrastructure"])
                            )
                        ):
                            reason = "inner layer imports infrastructure or HTTP"
                        if layer == "domain" and parts[:3] == ["modules", name, "application"]:
                            reason = "domain imports application"
                    if reason:
                        errors.append(f"{src}:{node.lineno}: {reason}: {target}")
        if storage and storage != "none":
            if not methods.get("Repository") or not methods["Repository"] <= methods.get(
                "Adapter", set()
            ):
                errors.append(f"{folder}: missing async repository methods")
    if selected and selected not in graph:
        errors.append(f"Unknown module {selected}")
    visited = set()

    def visit(name, stack):
        if name in stack:
            errors.append("Cycle: " + " -> ".join(stack + [name]))
        elif name not in graph:
            errors.append(f"Missing dependency {name} for {stack[-1]}")
        elif name not in visited:
            visited.add(name)
            for dep in graph[name]:
                visit(dep, stack + [name])

    for name in graph:
        visit(name, [])
    return graph, errors
