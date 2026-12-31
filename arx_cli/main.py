import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from . import project
from .generate import MOD, NATIVE, identifier, migration, module, write
from .validate import inspect_project, manifest

KINDS = ("controller", "service", "repository", "model", "usecase", "migration", "event", "test")


def component(a):
    name = identifier(a.name)
    base = MOD / name
    if not (base / "module.py").is_file():
        raise ValueError("Create module first")
    kind = a.command.split(":")[1]
    if kind == "migration":
        return migration(name)
    label = a.label or "".join(x.title() for x in name.split("_")) + kind.title()
    if not re.fullmatch("[A-Z][A-Za-z0-9]{0,62}", label) or label in {
        "True",
        "None",
        "False",
        "Base",
        "Protocol",
        "Adapter",
        "String",
        "Mapped",
    }:
        raise ValueError("Expected PascalCase component")
    slug = re.sub(r"(?<!^)(?=[A-Z])", "_", label).lower()
    record = f"from dataclasses import dataclass\n\n@dataclass(frozen=True,slots=True)\nclass {label}:\n    id: str\n"
    if kind in {"service", "usecase", "controller"}:
        layer = "http" if kind == "controller" else "application"
        files = {
            f"{layer}/{slug}.py": f"class {label}:\n    async def execute(self) -> None:\n        raise NotImplementedError\n"
        }
    elif kind == "event":
        files = {f"domain/{slug}.py": record}
    elif kind == "model":
        files = {
            f"infrastructure/{slug}.py": f"""from sqlalchemy import String
from sqlalchemy.orm import Mapped,mapped_column
from kernel.db import Base

class {label}(Base):
    __tablename__="mod_{name[:24]}_{slug[:32]}"
    id:Mapped[str]=mapped_column(String(96),primary_key=True)
"""
        }
    elif kind == "repository":
        files = {
            f"application/{slug}.py": f"from typing import Protocol\n\nclass {label}(Protocol):\n    async def get(self,key:str)->str|None: ...\n",
            f"infrastructure/{slug}.py": f"from ..application.{slug} import {label}\n\nclass Adapter({label}):\n    async def get(self,key:str)->str|None:\n        raise NotImplementedError\n",
        }
    else:
        files = {
            f"tests/test_{slug}.py": f'from ..module import module\n\ndef test_{slug}():\n    assert module.name=="{name}"\n'
        }
    plan = {base / path: body for path, body in files.items()}
    for path in list(plan):
        init = path.parent / "__init__.py"
        if not init.exists():
            plan[init] = ""
    return plan


def initialize(target):
    dest = Path(target)
    if dest.exists() or dest.is_symlink():
        raise ValueError("Choose a new project directory")
    sources = [
        Path(x)
        for x in (
            "README.md",
            "pyproject.toml",
            "uv.lock",
            "Dockerfile",
            "docker-compose.yml",
            "compose.postgres.yml",
            ".gitignore",
            ".dockerignore",
            "alembic.ini",
            "alembic/env.py",
            "alembic/script.py.mako",
            "alembic/versions/0001_storage.py",
            "modules/__init__.py",
            ".github/workflows/ci.yml",
            "tests/test_extensions.py",
            "tests/test_services.py",
            "compose.production.yml",
            "integration/test_backends.py",
            "tests/test_kernel.py",
            "tests/test_architecture.py",
            "tests/test_cli.py",
        )
    ]
    for folder in ("docs", "docs/fa"):
        sources.extend(
            Path(folder) / f"{name}.md"
            for name in (
                "ARCHITECTURE",
                "CLI",
                "DATABASE",
                "DEPLOYMENT",
                "MODULE_DEVELOPMENT",
                "SECURITY",
                "TESTING",
                "EXTENSIONS",
                "SERVICES",
                "START",
                "CORE",
            )
        )
    for d in ("kernel", "api_server", "arx_cli"):
        sources.extend(Path(d).rglob("*.py"))
    sources.extend(Path("arx_cli/templates").glob("*.tpl"))
    if any(p.is_symlink() for p in sources):
        raise ValueError("Source symlinks are unsupported")
    plan = {dest / path: path.read_text() for path in sources}
    plan[dest / ".env.example"] = (
        "ENVIRONMENT=development\nDATABASE_URL=postgresql://localhost:5432/arxmod\n"
    )
    return plan


def main() -> int:
    cli = argparse.ArgumentParser(prog="arx", description="ArxMod development tools")
    sub = cli.add_subparsers(dest="command", required=True)
    for cmd in ["init", "make:module", *["make:" + x for x in KINDS]]:
        parser = sub.add_parser(cmd)
        parser.add_argument("name")
        parser.add_argument("--dry-run", action="store_true")
        if cmd == "make:module":
            parser.add_argument(
                "--type", choices=["simple", "integration", "domain"], default="simple"
            )
            parser.add_argument("--storage", choices=["store", "none", *NATIVE], default="store")
            for opt in ("tests", "docs"):
                parser.add_argument(
                    "--with-" + opt, action=argparse.BooleanOptionalAction, default=True
                )
            parser.add_argument("--public", action="store_true")
            parser.add_argument("--crud", action="store_true")
            parser.add_argument("--schema", metavar="JSON_FILE")
            parser.add_argument("--depends", action="append", default=[])
        elif cmd not in {"init", "make:migration"}:
            parser.add_argument("label", nargs="?")
    for cmd in ("module:list", "module:validate", "module:graph", "doctor"):
        parser = sub.add_parser(cmd)
        if cmd == "module:validate":
            parser.add_argument("name", nargs="?")
        if cmd == "module:graph":
            parser.add_argument("--format", choices=["mermaid", "json"], default="mermaid")
    controls = project.register(sub)
    a = cli.parse_args()
    try:
        if a.command in controls or project.needs_runtime(a):
            return project.execute(a, initialize)
        if (
            (not Path("kernel/modules/registry.py").is_file() and not Path("arx.toml").is_file())
            or MOD.is_symlink()
            or not (MOD / "__init__.py").is_file()
        ):
            raise ValueError("Run from an ArxMod source root")
        if a.command.startswith("make:") or a.command == "init":
            plan = (
                initialize(a.name)
                if a.command == "init"
                else module(a)
                if a.command == "make:module"
                else component(a)
            )
            write(plan, a.dry_run)
            return 0
        graph, errors = inspect_project(getattr(a, "name", None))
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        if a.command == "module:graph":
            if a.format == "json":
                print(json.dumps(graph, sort_keys=True))
            else:
                print("flowchart TD")
                for name, deps in graph.items():
                    print(f'    m_{name}["{name}"]')
                    for dep in deps:
                        print(f"    m_{name} --> m_{dep}")
        elif a.command == "module:list":
            for name in graph:
                print(name)
        elif a.command == "doctor":
            from kernel.config import Settings

            settings = Settings()
            expected = {"sql": {"mysql", "postgresql"}, "mongo": {"mongodb"}, "redis": {"redis"}}
            for name in graph:
                if settings.enabled_modules is not None and name not in settings.enabled_modules:
                    continue
                _, storage = manifest(MOD / name / "module.py")
                if storage in expected and settings.backend not in expected[storage]:
                    raise ValueError(
                        f"{name} requires {storage}, active backend is {settings.backend}"
                    )
            subprocess.run(
                [sys.executable, "-c", "from kernel.app import create_app; create_app().openapi()"],
                check=True,
            )
            print("OK: application, configured modules and OpenAPI (offline)")
        else:
            print("OK:", getattr(a, "name", None) or f"{len(graph)} modules")
        return 0
    except ModuleNotFoundError as exc:
        print(f"arx: missing {exc.name}. Run inside the project environment.", file=sys.stderr)
        return 1
    except (OSError, ValueError, SyntaxError, subprocess.SubprocessError) as exc:
        print("arx:", exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
