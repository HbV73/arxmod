from collections.abc import Callable, Iterable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from fastapi import APIRouter, FastAPI


@dataclass(frozen=True)
class Module:
    name: str
    router: APIRouter | None = None
    dependencies: tuple[str, ...] = ()
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None
    load_models: Callable[[], None] | None = None
    public: bool = False
    storage: str | None = None


def ordered(items: Iterable[Module]) -> list[Module]:
    items = list(items)
    index = {m.name: m for m in items}
    if len(index) != len(items):
        raise ValueError("Duplicate module")
    pending = set()
    seen = set()
    result = []

    def visit(name: str) -> None:
        if name in seen:
            return
        if name in pending:
            raise ValueError(f"Cyclic dependency at {name}")
        if name not in index:
            raise ValueError(f"Missing module {name}")
        pending.add(name)
        for dep in index[name].dependencies:
            visit(dep)
        pending.remove(name)
        seen.add(name)
        result.append(index[name])

    for name in sorted(index):
        visit(name)
    return result


def discover(enabled: list[str] | None = None) -> list[Module]:
    import modules

    items = []
    root = Path(modules.__file__).parent
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.name.startswith(("_", ".")):
            continue
        if enabled is not None and folder.name not in enabled:
            continue
        if not folder.name.isidentifier() or not (folder / "module.py").is_file():
            raise ValueError(f"Missing or invalid module definition in {folder.name}")
        spec = import_module(f"modules.{folder.name}.module").module
        if not isinstance(spec, Module) or spec.name != folder.name:
            raise ValueError(f"Invalid module {folder.name}")
        manifest = import_module(f"modules.{folder.name}.module")
        if spec.storage is None and hasattr(manifest, "storage"):
            from dataclasses import replace

            spec = replace(spec, storage=manifest.storage)
        items.append(spec)
    if enabled is not None and set(enabled) != {s.name for s in items}:
        raise ValueError("Unknown enabled module")
    return ordered(items)
