import json
import subprocess
import sys
import tomllib
from unittest.mock import Mock

import pytest

from arx_cli import project
from build_cli import build
from kernel.app import create_app
from kernel.config import Settings


@pytest.fixture(scope="module")
def launcher(tmp_path_factory):
    path = tmp_path_factory.mktemp("bin") / "arx"
    build(path)
    return path


@pytest.fixture
def run(launcher, tmp_path):
    def execute(*args, root=tmp_path, fail=False):
        result = subprocess.run(
            [sys.executable, "-I", "-S", str(launcher), *args],
            cwd=root,
            text=True,
            capture_output=True,
        )
        assert result.returncode == (1 if fail else 0), result.stderr
        return result.stdout

    return execute


@pytest.mark.parametrize(
    "preset,db",
    list(
        zip(project.PRESETS, ["postgresql", "mongodb", "mysql", "redis", "postgresql"], strict=True)
    ),
)
def test_presets(run, tmp_path, preset, db, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    run("new", "arxflow", "--no-git", "--preset", preset, "--db", db)
    root = tmp_path / "arxflow"
    assert not (root / ".git").exists()
    assert not list((root / "modules").glob("*/module.py"))
    env = root / ".env"
    assert env.stat().st_mode & 0o777 == 0o600
    s = Settings(_env_file=env)
    assert s.backend == db and s.features == set(project.PRESETS[preset])
    assert create_app(s, extensions=[]).openapi()["info"] == {
        "title": "arxflow",
        "version": "0.1.0",
    }
    lock = tomllib.loads((root / "uv.lock").read_text())
    assert any(p["name"] == "arxflow" and p["version"] == "0.1.0" for p in lock["package"])
    services = json.loads((root / "compose.dev.yaml").read_text())["services"]
    assert "ports" not in services["db"]
    assert services["api"]["ports"] == ["127.0.0.1::8000"]
    assert s.database_url.get_secret_value() not in run("config:show", root=root)
    before = env.read_bytes()
    run("setup", root=root)
    run("new", "arxflow", fail=True)
    assert env.read_bytes() == before


def test_standalone(run, tmp_path):
    run("new", "../escape", fail=True)
    run("new", "demo", "--dry-run")
    root = tmp_path / "demo"
    assert not root.exists()
    run("new", "demo", "--no-interaction")
    assert not subprocess.check_output(["git", "remote"], cwd=root)
    subprocess.run(["git", "check-ignore", ".env", ".env.db"], cwd=root, check=True)
    run("make:module", "contacts", root=root)
    run("module:validate", root=root)
    run("feature:enable", "scheduler", root=root, fail=True)
    run("feature:enable", "jobs", root=root)
    run("feature:enable", "scheduler", root=root)
    run("feature:disable", "jobs", root=root, fail=True)
    assert "scheduler on" in run("feature:list", root=root)
    run("feature:disable", "scheduler", root=root)
    run("feature:enable", "tenancy", root=root, fail=True)
    (root / ".env.db").unlink()
    run("setup", root=root, fail=True)


def test_local(run, tmp_path):
    run("new", "demo", "--no-docker", "--no-git")
    root = tmp_path / "demo"
    assert not (root / "compose.dev.yaml").exists()
    assert "127.0.0.1" in (root / ".env").read_text()
    run("up", root=root, fail=True)


PEM = "-----BEGIN PUBLIC KEY-----\nQUJD\n-----END PUBLIC KEY-----\n"


@pytest.mark.parametrize("suffix", ["", "\x00", "\x00\n", "\x00\x00"])
def test_compose_sequence(monkeypatch, suffix):
    calls = []

    def invoke(args, **kw):
        calls.append(args)
        if "exec" in args:
            return Mock(stdout=PEM + suffix)
        if "run" in args or "api" in args:
            assert kw["env"]["ARX_MYSQL_PEM"] == PEM
        return Mock(stdout="127.0.0.1:8001")

    monkeypatch.setattr(subprocess, "run", invoke)
    meta = {"db": "mysql", "docker": True}
    project.control("up", meta, {"jobs"})
    assert calls[0][-2:] == ["--wait", "db"]
    assert calls[1][-1] == "/var/lib/mysql/public_key.pem"
    assert calls[2][-1] == "kernel.migrate"
    assert calls[3][-2:] == ["api", "worker"]
    project.control("down", meta, set())
    assert calls[-1][-1] == "down" and "-v" not in calls[-1]


@pytest.mark.parametrize("raw", ["", PEM[:-10], PEM.replace("QUJD", "QU\x00JD"), PEM + "garbage"])
def test_mysql_rejects_bad_envelope(raw):
    with pytest.raises(ValueError, match="public_key.pem"):
        project.mysql_public_key(raw)


def snapshot(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_core_lifecycle(run, tmp_path, monkeypatch):
    import os
    import shutil
    from pathlib import Path

    from arx_cli import core
    from arx_cli.main import initialize

    run("new", "demo", "--preset", "saas", "--no-git")
    root = tmp_path / "demo"
    assert not (root / "kernel").exists() and not (root / "arx_cli").exists()
    assert not list((root / "alembic/versions").glob("*.py"))
    run("make:module", "contacts", root=root)
    (root / "alembic/versions/custom.txt").write_text("product")
    (root / "pyproject.toml").open("a").write("\n[tool.demo]\ncustom = true\n")
    before = snapshot(root)
    prefix = Path("starter")
    plan = {str(p.relative_to(prefix)): body for p, body in initialize(prefix).items()}
    v = "0.6.99"
    plan["kernel/__init__.py"] += "\nUPGRADE_TEST = True\n"
    candidate = tmp_path / core.filename(v)
    data = core.wheel(plan, v)
    candidate.write_bytes(data)
    args = ["--version", v, "--wheel", str(candidate), "--sha256", core.digest(data)]
    run("core:upgrade", *args[:-1], "0" * 64, root=root, fail=True)
    run("core:check", *args, root=root)
    run("core:upgrade", *args, "--dry-run", root=root)
    assert snapshot(root) == before

    def verify(expected):
        assert expected in run("core:version", root=root)
        if shutil.which("uv"):
            subprocess.run(["uv", "lock", "--check", "--offline"], cwd=root, check=True)
            folder = tmp_path / ("lib" + expected)
            subprocess.run(
                [
                    "uv",
                    "pip",
                    "install",
                    "--offline",
                    "--no-deps",
                    "--target",
                    str(folder),
                    str(root / "vendor" / core.filename(expected)),
                ],
                check=True,
            )
            subprocess.run(
                [
                    sys.executable,
                    "-S",
                    "-c",
                    "import kernel; from importlib.metadata import version; assert version('arxmod-core')=="
                    + repr(expected)
                    + "; assert hasattr(kernel,'UPGRADE_TEST')=="
                    + str(expected == v),
                ],
                cwd=root,
                env={**os.environ, "PYTHONPATH": str(folder)},
                check=True,
            )

    run("core:upgrade", *args, root=root)
    verify(v)
    after = snapshot(root)
    for path in before.keys() - {"arx.toml", "pyproject.toml", "uv.lock"}:
        assert after[path] == before[path]
    run("core:rollback", "--dry-run", root=root)
    assert after == snapshot(root)
    run("core:rollback", root=root)
    verify(project.VERSION)
    restored = snapshot(root)
    assert all(restored[path] == body for path, body in before.items())
    run("core:rollback", root=root, fail=True)


def test_tampered_core(run, tmp_path):
    run("new", "demo", "--no-git")
    root = tmp_path / "demo"
    next((root / "vendor").glob("*.whl")).write_bytes(b"broken")
    run("core:version", root=root, fail=True)
    run("up", root=root, fail=True)


def test_incompatible_core(run, tmp_path):
    from pathlib import Path

    from arx_cli import core
    from arx_cli.main import initialize

    prefix = Path("starter")
    plan = {str(p.relative_to(prefix)): body for p, body in initialize(prefix).items()}
    plan["pyproject.toml"] = plan["pyproject.toml"].replace("redis>=7.4", "redis>=7.5")
    data = core.wheel(plan, "0.6.99")
    candidate = tmp_path / "changed.whl"
    candidate.write_bytes(data)
    run("new", "demo", "--no-git")
    root = tmp_path / "demo"
    before = snapshot(root)
    run(
        "core:upgrade",
        "--version",
        "0.6.99",
        "--wheel",
        str(candidate),
        "--sha256",
        core.digest(data),
        root=root,
        fail=True,
    )
    assert snapshot(root) == before


def test_remote_core_download(monkeypatch):
    from arx_cli import core, distribution

    def fake(url, limit):
        if url.endswith("/SHA256SUMS"):
            return f"{core.digest(b'wheel')}  {core.filename('0.6.1')}\n".encode()
        assert url.endswith("/v0.6.1/" + core.filename("0.6.1"))
        return b"wheel"

    monkeypatch.setattr(distribution, "fetch", fake)
    assert core.download("0.6.1") == (b"wheel", core.digest(b"wheel"))
    with pytest.raises(ValueError):
        core.download("0.6.2")


def test_two_migration_histories(run, tmp_path):
    import os
    import zipfile

    run("new", "demo", "--no-git")
    root = tmp_path / "demo"
    lib = tmp_path / "installed"
    with zipfile.ZipFile(next((root / "vendor").glob("*.whl"))) as z:
        z.extractall(lib)
    (root / "alembic/versions/product.py").write_text(
        """from alembic import op
import sqlalchemy as sa
revision = "p1"
down_revision = None

def upgrade():
    op.create_table("contacts",sa.Column("id",sa.Integer,primary_key=True))
"""
    )
    # Exercise Alembic itself with a synchronous in-memory test connection.
    script = """from types import SimpleNamespace
from unittest.mock import patch
from sqlalchemy import create_engine, text
import kernel
from kernel import migrate
from pathlib import Path
assert Path(kernel.__file__).resolve().is_relative_to(Path('../installed').resolve())
engine=create_engine('sqlite://')
class Connection:
    async def __aenter__(self):
        self.conn=engine.connect()
        return self
    async def __aexit__(self,*args):
        self.conn.close()
    async def run_sync(self,fn):
        fn(self.conn)
class DB:
    def __init__(self,*args):
        self.engine=SimpleNamespace(connect=Connection)
    async def close(self):
        pass
with patch('kernel.persistence.sql.SQL',DB):
    migrate.main()
    migrate.main()
with engine.connect() as conn:
    assert conn.scalar(text('select version_num from arxmod_core_version'))=='0001_storage'
    assert conn.scalar(text('select version_num from alembic_version'))=='p1'
    for table in ('arxmod_records','contacts'):
        conn.execute(text('select * from '+table))
"""
    subprocess.run(
        [sys.executable, "-c", script],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(lib), "DATABASE_URL": "postgresql://localhost/app"},
        check=True,
    )
