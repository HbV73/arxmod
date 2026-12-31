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
