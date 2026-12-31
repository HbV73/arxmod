"""Plan changes in memory, then create new files exclusively."""

import json
import keyword
import re
import shutil
import subprocess
from importlib.resources import files
from pathlib import Path
from string import Template
from uuid import uuid4

TEMPLATES = files("arx_cli") / "templates"
MOD = Path("modules")
NATIVE = {
    "sql": ("sql", "SQL"),
    "mongo": ("document", "Mongo"),
    "redis": ("document", "RedisStore"),
}
TYPES = {"str": "demo", "int": 1, "float": 1.5, "bool": True}


def identifier(name: str) -> str:
    if (
        not re.fullmatch("[a-z][a-z0-9]*(?:_[a-z0-9]+)*", name)
        or len(name) > 40
        or keyword.iskeyword(name)
    ):
        raise ValueError(f"Invalid snake_case identifier: {name}")
    return name


def render(template, **values):
    return Template((TEMPLATES / f"{template}.tpl").read_text()).substitute(**values)


def write(plan: dict[Path, str], dry: bool) -> None:
    for dest, body in plan.items():
        if dest.exists() or any(p.is_symlink() for p in (dest, *dest.parents)):
            raise ValueError(f"Refusing existing file or symlink: {dest}")
        if dest.suffix == ".py":
            compile(body, str(dest), "exec")
    if dry:
        for path in plan:
            print("+", path)
        return
    created = []
    folders: set[Path] = set()
    try:
        for dest, body in plan.items():
            folders.update(p for p in dest.parents if not p.exists())
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("x", encoding="utf-8") as f:
                created.append(dest)
                f.write(body)
        python = [str(x) for x in created if x.suffix == ".py"]
        if python and shutil.which("ruff"):
            for args in (["check", "--select", "I", "--fix"], ["format"]):
                subprocess.run(["ruff", *args, "--quiet", *python], check=True)
    except BaseException:
        for p in created:
            p.unlink(missing_ok=True)
        for folder in sorted(folders, key=lambda p: -len(p.parts)):
            try:
                folder.rmdir()
            except OSError:
                pass
        raise
    print(f"Created {len(created)} files")


def schema(path):
    fields = json.loads(Path(path).read_text()) if path else {"value": "str"}
    if not isinstance(fields, dict) or not fields:
        raise ValueError("Expected a non-empty JSON object")
    reserved = set(
        "construct copy dict from_orm json parse_file parse_obj parse_raw schema schema_json update_forward_refs validate".split()
    )

    lines = []
    example = {}
    for field, t in fields.items():
        identifier(field)
        if (
            not isinstance(t, str)
            or t not in TYPES
            or field in reserved
            or field.startswith("model_")
        ):
            raise ValueError(f"Unsupported field {field} or type")
        lines.append(f"    {field}: {t}")
        example[field] = TYPES[t]
    return (
        "from pydantic import BaseModel, ConfigDict\n\n\nclass Record(BaseModel):\n    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)\n"
        + "\n".join(lines)
        + "\n",
        example,
    )


def module(args):
    name = identifier(args.name)
    base = MOD / name
    if base.exists() or base.is_symlink():
        raise ValueError(f"{base} already exists")
    deps = tuple(identifier(v) for v in args.depends)
    if len(set(deps)) != len(deps) or any(not (MOD / d / "module.py").is_file() for d in deps):
        raise ValueError("Duplicate or unknown dependency")
    mode = args.storage
    if args.schema:
        args.crud = True
    if args.crud and mode == "none":
        raise ValueError("CRUD requires persistence")
    dto, sample = schema(args.schema)
    files = {
        "__init__.py": "",
        "application/__init__.py": "",
        "http/__init__.py": "",
        "application/dto.py": dto,
        "public.py": "from .application.dto import Record as Record\n",
        "http/schemas.py": "from ..application.dto import Record as Record\n",
    }
    options = ""
    manifest = f"from kernel.modules.registry import Module\n\nfrom .http.routes import router\n\nkind={args.type!r}\nstorage={mode!r}\n"
    if mode in NATIVE:
        package, cls = NATIVE[mode]
        manifest = (
            f"from contextlib import asynccontextmanager\nfrom kernel.persistence.{package} import {cls}\n"
            + manifest
            + f'''
@asynccontextmanager
async def startup(app):
    if not isinstance(app.state.backend,{cls}):
        raise RuntimeError("{name} requires {mode}")
    yield
'''
        )
        options = ",lifespan=startup"
    if mode == "sql":
        options += ",load_models=load_models"
        manifest += "\ndef load_models():\n    from .infrastructure.models import records\n    return records.metadata\n"
        files["infrastructure/models.py"] = f"""from sqlalchemy import Table,Column,String,Text
from kernel.db import Base

records=Table("mod_{name}",Base.metadata,Column("id",String(96),primary_key=True),Column("payload",Text,nullable=False),mysql_collate="utf8mb4_bin",mysql_charset="utf8mb4")
"""
    files["module.py"] = (
        manifest
        + f'\nmodule=Module(name="{name}",router=router,dependencies={deps!r},public={args.public!r}{options})\n'
    )
    if args.type == "domain":
        files["domain/__init__.py"] = ""
        files["domain/entities.py"] = dto
        files["application/dto.py"] = "from ..domain.entities import Record as Record\n"
        files["domain/exceptions.py"] = "class DomainError(Exception):\n    pass\n"
    if args.type == "integration":
        files["infrastructure/__init__.py"] = ""
        files["infrastructure/client.py"] = render("integration")
        files["application/gateway.py"] = """from typing import Protocol

class Gateway(Protocol):
    async def exchange(self,message:str)->str: ...

async def dispatch(client:Gateway,message:str)->str:
    return await client.exchange(message)
"""
    if mode != "none":
        files["application/ports.py"] = render("ports")
        files["application/service.py"] = render("service")
        files["infrastructure/__init__.py"] = ""
        files["infrastructure/repository.py"] = render(mode, name=name)
        files["http/controllers.py"] = render("controllers")
        field = "store" if mode == "store" else "backend"
        files["http/deps.py"] = f"""from fastapi import Request

from ..application.service import Service
from ..infrastructure.repository import Adapter
from .controllers import Controller


def controller(request:Request)->Controller:
    return Controller(Service(Adapter(request.app.state.{field})))
"""
    else:
        files["application/service.py"] = 'def ping()->str:\n    return "pong"\n'
    files["http/routes.py"] = (
        render("routes", name=name)
        if args.crud
        else f'''from fastapi import APIRouter
from kernel.http.response import ApiResponse
{"from ..application.service import ping" if mode == "none" else ""}
router=APIRouter(prefix="/{name}",tags=["{name}"])

@router.get("/ping")
async def health()->ApiResponse[str]:
    return ApiResponse[str](data={"ping()" if mode == "none" else repr("pong")})
'''
    )
    if args.with_tests:
        files["tests/__init__.py"] = ""
        files["tests/test_service.py"] = (
            render("test", sample=repr(sample))
            if mode != "none"
            else 'from ..application.service import ping\n\ndef test_ping():\n    assert ping()=="pong"\n'
        )
        api = """from fastapi import FastAPI
from fastapi.testclient import TestClient

from ..http.routes import router


def test_api():
    app=FastAPI()
    app.include_router(router)
"""
        if args.crud:
            api += (
                """    from unittest.mock import AsyncMock
    from ..http.deps import controller
    stub=AsyncMock()
    stub.save.side_effect=lambda key,body: body
    app.dependency_overrides[controller]=lambda:stub
"""
                + f"""    with TestClient(app) as client:
        response=client.post("/{name}",json={sample!r})
        assert response.status_code==201
        assert response.json()["data"]["record"]=={sample!r}
"""
            )
        else:
            api += f'    with TestClient(app) as client:\n        assert client.get("/{name}/ping").status_code==200\n'
        files["tests/test_api.py"] = api
    if args.with_docs:
        files["README.md"] = (
            f"# {name}\n\nTemplate: {args.type}. Storage: {mode}. Public: {args.public}.\n\nRoutes: /api/v1/{name}"
            + (" (POST), /{key} (GET, PUT, DELETE)" if args.crud else "/ping (GET)")
            + f"\n\nValidate with `arx module:validate {name}`.\n"
        )
    plan = {base / path: content for path, content in files.items()}
    if mode == "sql":
        plan.update(migration(name, True))
    return plan


def migration(name, initial=False):
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
    rev = uuid4().hex[:12]
    body = f'"""Schema for {name}."""\nrevision={rev!r}\ndown_revision={head!r}\n'
    if initial:
        body = (
            "from alembic import op\nimport sqlalchemy as sa\n"
            + body
            + f"""
def upgrade():
    op.create_table("mod_{name}",sa.Column("id",sa.String(96),primary_key=True),sa.Column("payload",sa.Text(),nullable=False),mysql_charset="utf8mb4",mysql_collate="utf8mb4_bin")

def downgrade():
    op.drop_table("mod_{name}")
"""
        )
    else:
        body += '\ndef upgrade():\n    raise NotImplementedError("Define upgrade before applying")\n\ndef downgrade():\n    raise NotImplementedError("Define downgrade before applying")\n'
    return {Path(f"alembic/versions/{rev}_{name}.py"): body}
