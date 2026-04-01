from __future__ import annotations

import importlib
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter

if TYPE_CHECKING:
    from fastapi import FastAPI


def _iter_module_dirs() -> list[tuple[str, Path]]:
    import modules as mod_pkg

    root = Path(next(iter(mod_pkg.__path__)))
    return [
        (sub.name, sub)
        for sub in sorted(root.iterdir())
        if sub.is_dir() and not sub.name.startswith("_")
    ]


def load_domain_routers() -> list[tuple[str, APIRouter]]:
    """Load HTTP routers from each domain package.

    Resolution order (Laravel-style first):
    1. ``modules/<pkg>/http/routes.py`` → ``router``
    2. ``modules/<pkg>/router.py`` → ``router`` (legacy)
    """
    routers: list[tuple[str, APIRouter]] = []
    for name, sub in _iter_module_dirs():
        if (sub / "http" / "routes.py").is_file():
            mod_name = f"modules.{name}.http.routes"
        elif (sub / "router.py").is_file():
            mod_name = f"modules.{name}.router"
        else:
            continue
        mod = importlib.import_module(mod_name)
        r = getattr(mod, "router", None)
        if isinstance(r, APIRouter):
            routers.append((name, r))
    return routers


def run_module_hooks(app: FastAPI) -> None:
    """Call ``register(app)`` on every module that exposes it.

    This allows domain modules to register services on ``app.state``
    (e.g. auth registers its ``AuthUserLookup`` implementation).
    """
    for name, _sub in _iter_module_dirs():
        try:
            mod = importlib.import_module(f"modules.{name}")
        except ImportError:
            continue
        register_fn = getattr(mod, "register", None)
        if callable(register_fn):
            register_fn(app)
