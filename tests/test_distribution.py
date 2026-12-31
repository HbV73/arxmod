import os
import subprocess
from pathlib import Path

import pytest

from arx_cli import distribution as dist
from arx_cli.project import VERSION
from build_cli import package


@pytest.fixture
def offline(tmp_path):
    folder = tmp_path / "assets"
    package(folder)
    fake = tmp_path / "curl"
    fake.write_text("""#!/usr/bin/env bash
set -eu
url="${!#}"
if [[ " $* " == *" https://github.com/HbV73/arxmod/releases/latest/download/install.sh -o "* ]]; then
    cp "$TMPASSET/install.sh" "$url"
    exit 0
fi
case "$url" in
  https://github.com/HbV73/arxmod/releases/latest/download/SHA256SUMS|https://github.com/HbV73/arxmod/releases/download/v"$TESTVER"/SHA256SUMS)
    cat "$TMPASSET/SHA256SUMS";;
  https://github.com/HbV73/arxmod/releases/download/v"$TESTVER"/arx-"$TESTVER".pyz)
    cat "$TMPASSET/arx-$TESTVER.pyz";;
  *) exit 22;;
esac
""")
    fake.chmod(0o755)
    env = {
        **os.environ,
        "PATH": str(tmp_path) + ":" + os.environ["PATH"],
        "HOME": str(tmp_path),
        "TMPASSET": str(folder),
        "TESTVER": VERSION,
    }
    env.pop("PYTHONPATH", None)

    def run(*cmd, fail=False):
        r = subprocess.run(
            cmd,
            cwd=tmp_path,
            env=env,
            text=True,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        assert bool(r.returncode) == fail, (r.stdout, r.stderr)
        return r.stdout + r.stderr

    return run, folder, tmp_path / ".local/bin/arx"


def test_lifecycle(offline, tmp_path):
    run, folder, cli = offline
    run("bash", str(Path("install.sh").resolve()))
    assert cli.read_bytes() == (folder / "arx.pyz").read_bytes()
    assert run(cli, "version").strip() == "ArxMod " + VERSION
    run(cli, "new", "product", "--no-git", "--preset", "saas")
    before = (tmp_path / "product/.env").read_bytes()
    assert "No newer" in run(cli, "update:check")
    run(cli, "self-update", "--version", VERSION)
    run(folder / "install.sh", "--version", VERSION)
    assert (tmp_path / ".bashrc").read_text().count(dist.LINE) == 1
    run(cli, "uninstall", fail=True)
    assert cli.is_file()
    run(cli, "uninstall", "--yes")
    assert not cli.exists()
    assert (tmp_path / "product/.env").read_bytes() == before


def test_preserve_on_error(offline, tmp_path):
    run, folder, cli = offline
    run(folder / "install.sh", "--no-path")
    assert not (tmp_path / ".bashrc").exists()
    before = cli.read_bytes()
    (folder / f"arx-{VERSION}.pyz").write_bytes(b"corrupt")
    assert "SHA256 mismatch" in run(cli, "self-update", "--version", VERSION, fail=True)
    run(cli, "self-update", "--version", "../bad", fail=True)
    run(cli, "self-update", "--version", "0.0.0", fail=True)
    assert cli.read_bytes() == before
    (folder / "SHA256SUMS").write_text("")
    run(cli, "update:check", fail=True)
    assert cli.read_bytes() == before


def test_refuse_foreign_files(offline, tmp_path):
    run, folder, cli = offline
    cli.parent.mkdir(parents=True)
    cli.write_text("foreign")
    run(folder / "install.sh", fail=True)
    assert cli.read_text() == "foreign"
    cli.unlink()
    cli.symlink_to(folder / "arx.pyz")
    run(folder / "install.sh", fail=True)
    run(cli, "uninstall", "--yes", fail=True)
    assert cli.is_symlink()


@pytest.mark.parametrize(
    "data", [b"bad", b"f" * 64 + b"  arx-0.0.0.pyz\n", (b"0" * 64 + b"  arx-0.6.0.pyz\n") * 2]
)
def test_bad_manifest(monkeypatch, data):
    monkeypatch.setattr(dist, "fetch", lambda *a: data)
    with pytest.raises(ValueError):
        dist.release("0.6.0")
