import ast
from pathlib import Path

from kernel.modules.registry import discover

ROOT = Path(__file__).resolve().parents[1]


def imports(path):
    for n in ast.walk(ast.parse(path.read_text())):
        if isinstance(n, ast.Import):
            yield from (a.name for a in n.names)
        if isinstance(n, ast.ImportFrom):
            yield n.module or ""


def test_kernel_independence():
    for path in (ROOT / "kernel").rglob("*.py"):
        assert not any(name.startswith("modules.") for name in imports(path)), path


def test_modules_discoverable():
    discover()


def test_layer_dependencies():
    for path in (ROOT / "modules").rglob("*.py"):
        own = path.relative_to(ROOT / "modules").parts
        for name in imports(path):
            symbols = name.split(".")
            if symbols[0] == "modules" and len(symbols) > 1 and symbols[1] != own[0]:
                assert symbols[2:3] == ["public"], (path, name)
            if len(own) > 1 and own[1] in {"domain", "application"}:
                assert not set(symbols).intersection(
                    {
                        "fastapi",
                        "starlette",
                        "sqlalchemy",
                        "pymongo",
                        "redis",
                        "infrastructure",
                        "http",
                    }
                ), (path, name)


def test_selection():
    import pytest

    assert discover([]) == []
    with pytest.raises(ValueError, match="Unknown"):
        discover(["__absent__"])
