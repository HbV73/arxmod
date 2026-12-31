"""Standard-library installer. Also embedded verbatim in the release shell script."""

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

BASE = "https://github.com/HbV73/arxmod/releases"
NUMBER = r"(?:0|[1-9][0-9]{0,5})"
VERSION_PATTERN = rf"{NUMBER}\.{NUMBER}\.{NUMBER}"
LINE = 'export PATH="$HOME/.local/bin:$PATH" # ArxMod CLI'


def fetch(url, limit):
    if not shutil.which("curl"):
        raise ValueError("Install curl first")
    result = subprocess.run(
        [
            "curl",
            "-q",
            "--proto",
            "=https",
            "--proto-redir",
            "=https",
            "-fsSL",
            "--connect-timeout",
            "15",
            "--max-time",
            "180",
            "--retry",
            "3",
            "--max-filesize",
            str(limit),
            url,
        ],
        stdout=subprocess.PIPE,
        check=True,
    )
    if not result.stdout or len(result.stdout) > limit:
        raise ValueError("Empty or oversized release file")
    return result.stdout


def release(version=None):
    if version is not None and not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("Expected a version like 0.6.0")
    url = f"{BASE}/download/v{version}" if version else f"{BASE}/latest/download"
    manifest = fetch(url + "/SHA256SUMS", 16384).decode("ascii")
    entries = re.findall(rf"^([a-f0-9]{{64}})  arx-({VERSION_PATTERN})\.pyz$", manifest, re.M)
    if len(entries) != 1 or (version is not None and entries[0][1] != version):
        raise ValueError("Invalid or mismatched release manifest")
    digest, found = entries[0]
    return found, digest


def target():
    return Path.home() / ".local/bin/arx"


def require_installed():
    path = target()
    if (
        path.is_symlink()
        or not path.is_file()
        or Path(sys.argv[0]).resolve() != path.resolve()
        or not zipfile.is_zipfile(path)
    ):
        raise ValueError("Run the installed standalone launcher at ~/.local/bin/arx")
    return path


def path_setup():
    rc = Path.home() / ".bashrc"
    if rc.is_symlink():
        print("Linked .bashrc left unchanged")
        return
    if not rc.exists() or LINE.encode() not in rc.read_bytes().splitlines():
        with rc.open("ab") as out:
            out.write(("\n" + LINE + "\n").encode())


def install(found, digest):
    dest = target()
    if dest.is_symlink():
        raise ValueError("Refusing to overwrite a symlink")
    if dest.exists():
        if not dest.is_file() or not zipfile.is_zipfile(dest):
            raise ValueError("Existing ~/.local/bin/arx is not an ArxMod archive")
        with zipfile.ZipFile(dest) as z:
            if "arx_cli/starter.json" not in z.namelist():
                raise ValueError("Unexpected existing launcher")
    data = fetch(f"{BASE}/download/v{found}/arx-{found}.pyz", 32 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("SHA256 mismatch. Existing installation preserved")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        candidate = Path(temp) / "arx"
        candidate.write_bytes(data)
        output = subprocess.check_output(
            [sys.executable, "-I", "-S", str(candidate), "version"], text=True, timeout=30, cwd=temp
        )
        if output.strip() != f"ArxMod {found}":
            raise ValueError("Launcher version differs from release")
        candidate.chmod(0o755)
        candidate.replace(dest)
    print(f"Installed ArxMod {found} at {dest}")


def manage(args, current):
    if args.command == "uninstall":
        path = require_installed()
        if not args.yes and (
            not sys.stdin.isatty() or input(f"Remove {path}? [y/N] ").strip().lower() != "y"
        ):
            print("Cancelled. For unattended removal use --yes.")
            return 1
        path.unlink()
        print("Launcher removed. Projects, shell PATH and Docker data retained.")
        return 0
    if args.command == "self-update":
        require_installed()
    version = getattr(args, "version", None)
    found, digest = release(version)
    newer = tuple(map(int, found.split("."))) > tuple(map(int, current.split(".")))
    print(f"Installed {current} | Available {found}")
    if args.command == "update:check":
        print("Update available" if newer else "No newer version")
    elif version or newer:
        install(found, digest)
    else:
        print("No newer version")
    return 0


def bootstrap():
    if sys.version_info < (3, 11):  # noqa: UP036 - bootstrap precedes project installation
        raise ValueError("Python 3.11+ required")
    parser = argparse.ArgumentParser(prog="install.sh")
    parser.add_argument("--version")
    parser.add_argument("--no-path", action="store_true")
    args = parser.parse_args()
    for tool in ("git", "docker"):
        if not shutil.which(tool):
            print(f"Optional prerequisite missing: {tool}", file=sys.stderr)
    if (
        shutil.which("docker")
        and subprocess.run(["docker", "compose", "version"], stdout=subprocess.DEVNULL).returncode
    ):
        print("Install Docker Compose v2 before arx up", file=sys.stderr)
    install(*release(args.version))
    if not args.no_path:
        path_setup()
    print('Run: export PATH="$HOME/.local/bin:$PATH"')
    print("Then: arx new arxflow --preset saas && cd arxflow && arx up")


if __name__ == "__main__":
    try:
        bootstrap()
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        sys.exit(f"arx installer: {exc}")
