"""Build and manage the independent pure Python runtime package."""

import base64
import hashlib
import io
import json
import re
import tomllib
import zipfile
from pathlib import Path


def filename(version):
    return f"arxmod_core-{version}-py3-none-any.whl"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def wheel(plan, version):
    deps = tomllib.loads(plan["pyproject.toml"])["project"]["dependencies"]
    info = f"arxmod_core-{version}.dist-info"
    contents = {k: v for k, v in plan.items() if k.startswith("kernel/")}
    contents["kernel/migrations/versions/0001_storage.py"] = plan[
        "alembic/versions/0001_storage.py"
    ]
    contents[f"{info}/METADATA"] = (
        f"Metadata-Version: 2.1\nName: arxmod-core\nVersion: {version}\nRequires-Python: >=3.11\n"
        + "".join(f"Requires-Dist: {d}\n" for d in deps)
        + "\n"
    )
    contents[f"{info}/WHEEL"] = (
        "Wheel-Version: 1.0\nGenerator: arxmod\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    )
    contents["kernel/compat.json"] = json.dumps(
        {"api": 1, "schema": 1, "dependencies": deps, "version": version}
    )
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        rows = []
        for path, body in sorted(contents.items()):
            data = body.encode()
            sha = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            rows.append(f"{path},sha256={sha},{len(data)}\n")
            archive.writestr(zipfile.ZipInfo(path), data, compress_type=zipfile.ZIP_DEFLATED)
        archive.writestr(zipfile.ZipInfo(info + "/RECORD"), "".join(rows) + info + "/RECORD,,\n")
    return output.getvalue()


CONFIG = Path("arx.toml")
PY = Path("pyproject.toml")
LOCK = Path("uv.lock")
VENDOR = Path("vendor")


def register(sub):
    commands = ["core:version", "core:check", "core:upgrade", "core:rollback"]
    for cmd in commands:
        p = sub.add_parser(cmd)
        if cmd != "core:version":
            if cmd != "core:rollback":
                p.add_argument("--version", required=cmd == "core:upgrade")
                p.add_argument("--wheel", type=Path)
                p.add_argument("--sha256")
            if cmd != "core:check":
                p.add_argument("--dry-run", action="store_true")
    return commands


def validated(v):
    from .distribution import VERSION_PATTERN

    if not isinstance(v, str) or not re.fullmatch(VERSION_PATTERN, v):
        raise ValueError("Expected X.Y.Z")
    return v


def info(data, v):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for member in z.infolist():
                if not member.filename.startswith(
                    ("kernel/", f"arxmod_core-{v}.dist-info/")
                ) or ".." in member.filename.split("/"):
                    raise ValueError("Unexpected core wheel member")
            if z.testzip() or "kernel/migrations/versions/0001_storage.py" not in z.namelist():
                raise ValueError("Incomplete core wheel")
            spec = json.loads(z.read("kernel/compat.json"))
            meta = z.read(f"arxmod_core-{v}.dist-info/METADATA").decode().splitlines()
            if (
                "Name: arxmod-core" not in meta
                or f"Version: {v}" not in meta
                or "Requires-Python: >=3.11" not in meta
                or spec["version"] != v
            ):
                raise ValueError("Unexpected core identity")
            deps = [
                line.removeprefix("Requires-Dist: ")
                for line in meta
                if line.startswith("Requires-Dist: ")
            ]
            if deps != spec["dependencies"] or spec["api"] != 1 or spec["schema"] != 1:
                raise ValueError("Incompatible API, schema or dependency contract")
            revisions = {
                k: digest(z.read(k))
                for k in z.namelist()
                if k.startswith("kernel/migrations/versions/")
            }
            return deps, revisions
    except (zipfile.BadZipFile, KeyError, TypeError) as e:
        raise ValueError("Invalid core package") from e


def download(v):
    from .distribution import BASE, fetch

    base = f"{BASE}/download/v{v}/"
    manifest = fetch(base + "SHA256SUMS", 16384).decode("ascii")
    hashes = re.findall(r"^([a-f0-9]{64})  " + re.escape(filename(v)) + "$", manifest, re.M)
    if len(hashes) != 1:
        raise ValueError("Expected a single core wheel checksum")
    return fetch(base + filename(v), 32 * 1024 * 1024), hashes[0]


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Missing or ambiguous core pin. Check pyproject.toml and uv.lock")
    return text.replace(old, new, 1)


def replace_pins(py, lock, old, v, sha, newsha):
    before, after = filename(old), filename(v)
    py = once(py, "arxmod-core==" + old, "arxmod-core==" + v)
    py = once(py, "vendor/" + before, "vendor/" + after)
    marker = 'name = "arxmod-core"\nversion = '
    lock = once(lock, marker + f'"{old}"', marker + f'"{v}"')
    lock = once(lock, "sha256:" + sha, "sha256:" + newsha)
    if lock.count(before) != 3:
        raise ValueError("Unexpected wheel references. Check uv.lock")
    return py, lock.replace(before, after)


def read_state():
    if not CONFIG.exists():
        raise ValueError("Requires a 0.6 starter. Copied 0.5 kernels need manual migration")
    if any(p.is_symlink() for p in (CONFIG, PY, LOCK, VENDOR)):
        raise ValueError("Linked project metadata is unsupported")
    state = tomllib.loads(CONFIG.read_text())
    if state.get("format") != 1:
        raise ValueError("Unsupported arx.toml format")
    old = validated(state.get("core"))
    path = VENDOR / filename(old)
    if path.is_symlink() or digest(path.read_bytes()) != state.get("sha256"):
        raise ValueError("Installed core checksum mismatch")
    project = tomllib.loads(PY.read_text())
    if f"arxmod-core=={old}" not in project.get("project", {}).get("dependencies", []):
        raise ValueError("Core pin in pyproject.toml does not match arx.toml")
    replace_pins(PY.read_text(), LOCK.read_text(), old, old, state["sha256"], state["sha256"])
    return state


def apply_changes(changes):
    from .project import save

    saved = {}
    try:
        for path, text in changes.items():
            previous = path.read_text()
            save(path, text, True)
            saved[path] = previous
    except BaseException:
        for path, previous in saved.items():
            save(path, previous, True)
        raise


def manage(a):
    from .distribution import release

    state = read_state()
    old = state["core"]
    sha = state["sha256"]
    if a.command == "core:version":
        print("Core", old)
        return
    rollback = a.command == "core:rollback"
    if rollback:
        if not state.get("previous"):
            raise ValueError("No previous core recorded")
        v = validated(state["previous"])
        checksum = state.get("previous_sha256")
        previous = VENDOR / filename(v)
        if previous.is_symlink():
            raise ValueError("Refusing linked rollback wheel")
        data = previous.read_bytes()
    else:
        if a.wheel or a.sha256:
            if not (a.wheel and a.version and a.sha256):
                raise ValueError("Provide --version, --wheel and --sha256 together")
            v = validated(a.version)
            data, checksum = a.wheel.read_bytes(), a.sha256
        else:
            v = validated(a.version or release()[0])
            if v == old:
                info((VENDOR / filename(old)).read_bytes(), old)
                print("Verified core", old)
                return
            data, checksum = download(v)
        if tuple(map(int, v.split("."))) <= tuple(map(int, old.split("."))):
            raise ValueError("Choose a newer version or use core:rollback")
    if digest(data) != checksum:
        raise ValueError("Core checksum mismatch")
    if info(data, v) != info((VENDOR / filename(old)).read_bytes(), old):
        raise ValueError("Dependency or migration changes require a reviewed upgrade")
    path = VENDOR / filename(v)
    if path.is_symlink() or (path.exists() and path.read_bytes() != data):
        raise ValueError("Conflicting local wheel")
    py, lock = replace_pins(PY.read_text(), LOCK.read_text(), old, v, sha, checksum)
    manifest = once(CONFIG.read_text(), f'core = "{old}"', f'core = "{v}"')
    manifest = once(manifest, f'\nsha256 = "{sha}"', f'\nsha256 = "{checksum}"')
    manifest = re.sub(r"^previous(?:_sha256)? = .*\n", "", manifest, flags=re.M)
    if not rollback:
        manifest = manifest.replace(
            "format = 1\n", f'format = 1\nprevious = "{old}"\nprevious_sha256 = "{sha}"\n', 1
        )
        if tomllib.loads(manifest).get("previous") != old:
            raise ValueError("Unsupported arx.toml layout")
    for text in (py, lock, manifest):
        tomllib.loads(text)
    print(f"Core {old} -> {v}. API, schema and dependency declarations compatible.")
    if a.command == "core:check" or a.dry_run:
        print("No changes")
        return
    created = False
    try:
        if not path.exists():
            with path.open("xb") as out:
                created = True
                out.write(data)
        apply_changes({PY: py, LOCK: lock, CONFIG: manifest})
    except BaseException:
        if created:
            path.unlink(missing_ok=True)
        raise
    print(
        "Pins updated. Run arx test, then arx restart (Docker) or arx setup (local). No database changes applied."
    )
