"""Build the standalone launcher from a clean, trusted ArxMod checkout."""

import json
import tempfile
import zipapp
from pathlib import Path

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
        (Path(temp) / "arx_cli/starter.json").write_text(json.dumps(plan))
        (Path(temp) / "__main__.py").write_text(
            "from arx_cli.main import main\nraise SystemExit(main())\n"
        )
        zipapp.create_archive(temp, target, interpreter="/usr/bin/env python3", compressed=True)


if __name__ == "__main__":
    Path("dist").mkdir(exist_ok=True)
    build(Path(f"dist/arx-{VERSION}.pyz"))
