"""Product templates and the initial uv dependency graph."""

from .core import digest, filename


def templates(plan):
    excluded = ("kernel/", "arx_cli/", "tests/", "integration/", ".github/", "alembic/versions/")
    out = {k: v for k, v in plan.items() if not k.startswith(excluded)}
    out[".github/workflows/product.yml"] = """name: Product
on: [push, pull_request]
permissions:
  contents: read
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - uses: astral-sh/setup-uv@v6
      - run: uv sync --locked --extra dev
      - run: .venv/bin/python -m pytest -q
"""
    out["alembic/versions/.gitkeep"] = ""
    out["alembic/env.py"] = out["alembic/env.py"].replace(
        "    # A disabled",
        '    if kind == "table" and name in {"arxmod_records", "arxmod_core_version"}:\n        return False\n    # A disabled',
    )
    out["alembic/env.py"] = (
        out["alembic/env.py"]
        .replace("from alembic import context\n", "")
        .replace(
            "from kernel.persistence.sql import SQL",
            "from kernel.persistence.sql import SQL\n\nfrom alembic import context",
        )
    )
    out["tests/test_app.py"] = """from importlib.metadata import version

from api_server import app


def test_product():
    import tomllib
    from pathlib import Path

    assert version("arxmod-core") == tomllib.loads(Path("arx.toml").read_text())["core"]
    assert "/ready" in app.openapi()["paths"]
"""
    out["Dockerfile"] = (
        out["Dockerfile"]
        .replace("COPY arx_cli arx_cli\nCOPY kernel kernel", "COPY vendor vendor")
        .replace("--no-editable", "--no-install-project")
        .replace('CMD ["uvicorn"', 'CMD ["python","-m","uvicorn"')
    )
    return out


def configure(plan, name, v, data):
    f = filename(v)
    py = plan["pyproject.toml"]
    extras = py[py.index("[project.optional") : py.index("[tool.setuptools")]
    tools = py[py.index("[tool.pytest") : py.index("[project.scripts]")]
    plan["pyproject.toml"] = (
        f'''[project]
name = "{name}"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = ["arxmod-core=={v}"]

[tool.uv.sources]
arxmod-core = {{ path = "vendor/{f}" }}

'''
        + extras
        + tools.rstrip()
        + "\n"
    )
    lock = plan["uv.lock"]
    start = lock.index('[[package]]\nname = "arxmod"')
    end = lock.index("[[package]]", start + 1)
    old = lock[start:end]
    deps = old[old.index("dependencies =") : old.index("[package.optional")].rstrip()
    opt = old[old.index("[package.optional") : old.index("[package.metadata]")]
    runtime = "\n".join(
        line
        for line in old.split("[package.metadata]")[1].splitlines()
        if "{ name =" in line and "marker =" not in line
    )
    extra = "\n".join(line for line in old.splitlines() if 'marker = "extra ==' in line)
    plan["uv.lock"] = (
        lock[:start]
        + f'''[[package]]
name = "arxmod-core"
version = "{v}"
source = {{ path = "vendor/{f}" }}
{deps}
wheels = [
    {{ filename = "{f}", hash = "sha256:{digest(data)}" }},
]

[package.metadata]
requires-dist = [
{runtime}
]

[[package]]
name = "{name}"
version = "0.1.0"
source = {{ virtual = "." }}
dependencies = [
    {{ name = "arxmod-core" }},
]

{opt}[package.metadata]
requires-dist = [
    {{ name = "arxmod-core", path = "vendor/{f}" }},
{extra}
]
provides-extras = ["dev", "telemetry"]

'''
        + lock[end:]
    )
    plan["arx.toml"] = f'format = 1\ncore = "{v}"\nsha256 = "{digest(data)}"\n'
