import json
import subprocess
import sys
from pathlib import Path

import pytest

from arx_cli.main import main
from arx_cli.validate import inspect_project


@pytest.fixture
def run(tmp_path, monkeypatch):
    def execute(*args, code=0):
        monkeypatch.setattr(sys, "argv", ["arx", *args])
        assert main() == code

    root = tmp_path / "project"
    execute("init", str(root))
    assert not (root / ".env").exists()
    monkeypatch.chdir(root)
    return execute


@pytest.mark.parametrize(
    "name", ["../x", "class", "_internal", "two-names", "a.b", "Upper", "a" * 41]
)
def test_bad_names(run, name):
    run("make:module", name, code=1)
    assert not list(Path("modules").glob("*/module.py"))


def test_writer(run):
    run("make:module", "demo", "--dry-run")
    folder = Path("modules/demo")
    assert not folder.exists()
    run("make:module", "demo", "--no-with-docs", "--no-with-tests")
    assert not (folder / "tests").exists()
    assert not (folder / "README.md").exists()
    (folder / "public.py").write_text("# mine")
    run("make:module", "demo", code=1)
    assert (folder / "public.py").read_text() == "# mine"
    Path("modules/link").symlink_to(folder.resolve(), target_is_directory=True)
    run("make:event", "link", "ItemCreated", code=1)
    assert not (folder / "domain").exists()


def test_variants(run, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/unused")
    monkeypatch.setenv("ENABLED_MODULES", '["contacts", "notify"]')
    Path("schema.json").write_text('{"title":"str","count":"int","done":"bool"}')
    run("make:module", "contacts", "--schema", "schema.json", "--type", "domain")
    run(
        "make:module",
        "notify",
        "--type",
        "integration",
        "--storage",
        "none",
        "--depends",
        "contacts",
    )
    for mode in ("sql", "mongo", "redis"):
        run("make:module", "example_" + mode, "--storage", mode, "--crud")
    run("module:validate")
    run("doctor")
    subprocess.run([sys.executable, "-m", "pytest", "-q", "modules"], check=True)
    run("make:migration", "example_sql")
    assert len(list(Path("alembic/versions").glob("*.py"))) == 3


def test_components(run):
    run("make:module", "people")
    for kind in ("controller", "service", "repository", "event", "model", "usecase", "test"):
        run("make:" + kind, "people", "Sample" + kind.title())
    run("module:validate", "people")
    run("make:module", "people2", "--depends", "missing", code=1)
    run("make:module", "people2", "--crud", "--storage", "none", code=1)


def test_schema(run):
    for text in ('{"x":"eval()"}', '{"model_dump":"int"}', "[]"):
        Path("invalid.json").write_text(text)
        run("make:module", "example", "--schema", "invalid.json", code=1)
        assert not Path("modules/example").exists()


def test_rules(run, capsys):
    run("make:module", "alpha")
    run("make:module", "beta", "--depends", "alpha")
    capsys.readouterr()
    run("module:graph", "--format", "json")
    assert json.loads(capsys.readouterr().out) == {"alpha": [], "beta": ["alpha"]}
    run("module:list")
    assert capsys.readouterr().out.splitlines() == ["alpha", "beta"]
    path = Path("modules/beta/application/service.py")
    path.write_text("from ..infrastructure import repository\nfrom modules.alpha import private\n")
    run("module:validate", "beta", code=1)
    err = capsys.readouterr().err
    assert "service.py:1" in err and "service.py:2" in err
    path.write_text("from modules.alpha.public import Record\n")
    run("module:validate")
    Path("modules/alpha/module.py").write_text('module=Module(name="alpha",dependencies=("beta",))')
    assert "Cycle" in str(inspect_project()[1])


def test_validator_faults(run):
    run("make:module", "demo")
    base = Path("modules/demo")
    (base / "infrastructure/repository.py").write_text("class Adapter: pass")
    assert "async repository" in str(inspect_project()[1])
    (base / "http/routes.py").unlink()
    assert "missing" in str(inspect_project()[1])
    (base / "module.py").write_text("raise RuntimeError('must never execute')")
    run("module:validate", code=1)


def test_doctor_backend(run, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("ENABLED_MODULES", '["sql_only"]')
    run("make:module", "sql_only", "--storage", "sql")
    run("doctor", code=1)


def test_conflicting_routes(run):
    run("make:module", "one")
    run("make:module", "two")
    first = Path("modules/one/http/routes.py")
    Path("modules/two/http/routes.py").write_text(first.read_text())
    assert "duplicate route" in str(inspect_project()[1])
