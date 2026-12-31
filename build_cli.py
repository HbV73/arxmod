"""Build the standalone launcher from a clean, trusted ArxMod checkout."""

import hashlib
import json
import tempfile
import zipapp
from pathlib import Path

from arx_cli import core, starter
from arx_cli.main import initialize
from arx_cli.project import VERSION


def build(target):
    prefix = Path("starter")
    plan = {str(p.relative_to(prefix)): body for p, body in initialize(prefix).items()}
    if f'name = "arxmod"\nversion = "{VERSION}"' not in plan["pyproject.toml"]:
        raise ValueError("Build from the framework repository")
    with tempfile.TemporaryDirectory() as temp:
        for name, body in plan.items():
            if name.startswith("arx_cli/"):
                path = Path(temp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(body)
        (Path(temp) / "arx_cli" / core.filename(VERSION)).write_bytes(core.wheel(plan, VERSION))
        (Path(temp) / "arx_cli/starter.json").write_text(json.dumps(starter.templates(plan)))
        (Path(temp) / "__main__.py").write_text(
            "from arx_cli.main import main\nraise SystemExit(main())\n"
        )
        zipapp.create_archive(temp, target, interpreter="/usr/bin/env python3", compressed=True)


def package(folder):
    folder.mkdir(exist_ok=True)
    cli = folder / f"arx-{VERSION}.pyz"
    build(cli)
    import zipfile

    runtime = folder / core.filename(VERSION)
    with zipfile.ZipFile(cli) as z:
        runtime.write_bytes(z.read("arx_cli/" + runtime.name))
    alias = folder / "arx.pyz"
    alias.write_bytes(cli.read_bytes())
    alias.chmod(0o755)
    installer = folder / "install.sh"
    installer.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
command -v python3 >/dev/null || { echo 'Python 3.11+ required' >&2; exit 1; }
python3 -I -S - "$@" <<'ARX_PYTHON'
"""
        + Path("arx_cli/distribution.py").read_text()
        + "\nARX_PYTHON\n"
    )
    installer.chmod(0o755)
    (folder / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
            for p in (cli, alias, installer, runtime)
        )
    )


if __name__ == "__main__":
    package(Path("dist"))
