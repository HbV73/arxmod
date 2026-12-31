"""Standalone commands. Keep imports limited to the Python standard library."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from argparse import BooleanOptionalAction
from importlib.resources import files
from pathlib import Path

from . import core, starter
from .dev import BACKENDS, TOOLS, compose, credentials
from .distribution import manage

VERSION = "0.6.0"
WEB = "accounts rbac cache files rate_limit".split()
FULL = WEB + " events jobs scheduler audit notifications".split()
PRESETS = {
    "minimal": [],
    "website": WEB,
    "ecommerce": FULL,
    "lms": FULL,
    "saas": [*FULL, "tenancy"],
}
FLAGS = sorted([*PRESETS["saas"], "auth"])
QUALITY = {
    "test": ["python", "-m", "pytest", "-q"],
    "lint": ["ruff", "check", "."],
    "format": ["ruff", "format", "."],
}
RUNTIME = {
    "serve": ["uvicorn", "api_server:app", "--reload"],
    "migrate": ["python", "-m", "kernel.migrate"],
    "worker": ["python", "-m", "kernel.worker"],
}
META = Path(".arx.json")
ENV = Path(".env")


def register(sub):
    names = [
        "version",
        "setup",
        "up",
        "down",
        "restart",
        "status",
        "logs",
        "config:show",
        "feature:list",
        *QUALITY,
        *RUNTIME,
    ]
    for name in names:
        sub.add_parser(name)
    for name in ("feature:enable", "feature:disable"):
        sub.add_parser(name).add_argument("feature", choices=FLAGS)
        names.append(name)
    sub.add_parser("update:check", help="Check the latest GitHub release")
    sub.add_parser("self-update", help="Replace the standalone CLI").add_argument("--version")
    sub.add_parser("uninstall", help="Remove the standalone CLI").add_argument(
        "--yes", action="store_true"
    )
    names.extend(["update:check", "self-update", "uninstall"])
    p = sub.add_parser("new", help="Create an independent project")
    p.add_argument("name")
    p.add_argument("--preset", choices=PRESETS)
    p.add_argument("--db", choices=BACKENDS)
    for flag in ("docker", "git"):
        p.add_argument("--" + flag, action=BooleanOptionalAction, default=True)
    for flag in ("no-interaction", "install", "start", "dry-run"):
        p.add_argument("--" + flag, action="store_true")
    return [*names, "new", *core.register(sub)]


def settings(meta):
    db = meta["db"]
    docker = meta["docker"]
    url, passwords = credentials(db, docker)
    return (
        f"APP_NAME={meta['name']}\nAPP_VERSION=0.1.0\nENVIRONMENT=development\nDATABASE_URL={url}\n"
        f"FEATURES={json.dumps(PRESETS[meta['preset']], separators=(',', ':'))}\nOPEN_REGISTRATION=false\n"
    ), passwords


def save(path, content, replace=False):
    if path.is_symlink():
        raise ValueError(f"Refusing symlink {path}")
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as t:
        temp = Path(t.name)
        t.write(content)
    try:
        if replace:
            temp.replace(path)
        else:
            os.link(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def setup(meta):
    paths = [ENV, Path(".env.db")] if meta["docker"] else [ENV]
    if any(p.is_symlink() for p in paths):
        raise ValueError("Refusing linked settings")
    if all(p.is_file() for p in paths):
        return
    if any(p.exists() for p in paths):
        raise ValueError("Incomplete credentials. Restore the missing .env or .env.db from backup")
    for path, body in zip(paths, settings(meta), strict=False):
        save(path, body)


def scaffold(a, initialize):
    name = a.name
    if (
        not re.fullmatch("[a-z][a-z0-9]*(?:-[a-z0-9]+)*", name)
        or len(name) > 48
        or name == "arxmod"
    ):
        raise ValueError("Use a lowercase project slug, max 48 characters, e.g. arxflow")
    dest = Path(name)
    if dest.exists() or dest.is_symlink():
        raise ValueError("Choose a new project directory")
    if not a.no_interaction and not a.preset and sys.stdin.isatty():
        a.preset = input(f"Preset ({', '.join(PRESETS)}) [minimal]: ").strip() or "minimal"
        a.db = a.db or input(f"Database ({', '.join(BACKENDS)}) [postgresql]: ").strip()
    meta = dict(
        name=name,
        framework=VERSION,
        preset=a.preset or "minimal",
        db=a.db or "postgresql",
        docker=a.docker,
    )
    if meta["preset"] not in PRESETS or meta["db"] not in BACKENDS:
        raise ValueError("Unsupported preset or database")
    resource = files("arx_cli") / "starter.json"
    plan = (
        json.loads(resource.read_text())
        if resource.is_file()
        else {str(p.relative_to(dest)): v for p, v in initialize(dest).items()}
    )
    old = f'name = "arxmod"\nversion = "{VERSION}"'
    if any(old not in plan[key] for key in ("pyproject.toml", "uv.lock")):
        raise ValueError("Use the standalone arx launcher or the framework root")
    if f'name = "{name}"' in plan["uv.lock"]:
        raise ValueError("Project name conflicts with a locked dependency")
    if name == "arxmod-core":
        raise ValueError("Reserved project name")
    if resource.is_file():
        data = (files("arx_cli") / core.filename(VERSION)).read_bytes()
    else:
        data = core.wheel(plan, VERSION)
        plan = starter.templates(plan)
    starter.configure(plan, name, VERSION, data)
    plan[str(META)] = json.dumps(meta, indent=2) + "\n"
    plan["README.md"] = (
        f"# {name}\n\nArxMod {VERSION} · {meta['preset']} · {meta['db']}\n\nRun `arx setup` on a fresh checkout. See [Start](docs/START.md) · [فارسی](docs/fa/START.md).\n"
    )
    plan[".env.example"] = re.sub(
        "DATABASE_URL=.*", "DATABASE_URL=REPLACE_WITH_LOCAL_URL", settings(meta)[0]
    )
    if a.docker:
        plan["compose.dev.yaml"] = compose(meta["db"])
        plan["Dockerfile.tools"] = TOOLS
    print(json.dumps(meta))
    if a.dry_run:
        return
    dest.mkdir()
    original = Path.cwd()
    try:
        os.chdir(dest)
        try:
            for filename, body in plan.items():
                target = Path(filename)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(body)
            Path("vendor").mkdir()
            (Path("vendor") / core.filename(VERSION)).write_bytes(data)
            setup(meta)
        except Exception:
            os.chdir(original)
            shutil.rmtree(dest)
            raise
        if a.git:
            subprocess.run(["git", "init", "-b", "main"], check=True)
        if a.install:
            install(meta)
        if a.start:
            control("up" if a.docker else "serve", meta, PRESETS[meta["preset"]])
        print(f"cd {name} && arx " + ("up" if a.docker else "serve"))
    finally:
        os.chdir(original)


def docker_command():
    scope = hashlib.sha256(os.fsencode(Path.cwd())).hexdigest()[:16]
    return ["docker", "compose", "-p", "arx-" + scope, "-f", "compose.dev.yaml"]


def install(meta):
    if meta["docker"]:
        subprocess.run([*docker_command(), "build", "api", "tools"], check=True)
    else:
        subprocess.run(
            ["uv", "sync", "--locked", "--extra", "dev", "--extra", "telemetry"], check=True
        )


def features():
    if ENV.is_symlink():
        raise ValueError("Refusing linked settings")
    raw = ENV.read_text()
    rows = re.findall(r"^FEATURES=(.*)$", raw, re.M)
    if len(rows) != 1:
        raise ValueError("Expected one FEATURES JSON array in .env")
    values = json.loads(rows[0])
    if not isinstance(values, list) or any(x not in FLAGS for x in values):
        raise ValueError("Invalid feature list")
    return raw, set(values)


def change(cmd, flag, raw, active):
    if flag == "tenancy":
        raise ValueError(
            "Tenant isolation changes require a data migration. Use the saas preset for new projects"
        )
    if cmd == "feature:enable":
        active.add(flag)
    else:
        active.discard(flag)
    if "scheduler" in active and "jobs" not in active:
        raise ValueError("scheduler requires jobs")
    if active & {"rbac", "tenancy"} and not active & {"auth", "accounts"}:
        raise ValueError("Enable accounts or auth first")
    if "auth" in active and not re.search(r"^AUTH_TOKENS=\{.+\}$", raw, re.M):
        raise ValueError("Configure AUTH_TOKENS first")
    if "accounts" not in active and re.search(r"^OPEN_REGISTRATION=true$", raw, re.M | re.I):
        raise ValueError("Disable open registration first")
    save(
        ENV,
        re.sub(
            "^FEATURES=.*$",
            "FEATURES=" + json.dumps(sorted(active), separators=(",", ":")),
            raw,
            flags=re.M,
        ),
        True,
    )
    print("Updated .env. Restart the application to apply.")


def needs_runtime(a):
    delegated = a.command in ("doctor", "make:migration") or getattr(a, "storage", None) == "sql"
    return (
        not os.getenv("ARX_IN_RUNTIME")
        and delegated
        and META.is_file()
        and (files("arx_cli") / "starter.json").is_file()
    )


def mysql_public_key(raw: str) -> str:
    """Remove terminal padding only. The SQL adapter verifies the RSA key."""
    key = raw.rstrip("\x00\r\n \t")
    if (
        "\x00" in key
        or not key.startswith("-----BEGIN PUBLIC KEY-----\n")
        or not key.endswith("\n-----END PUBLIC KEY-----")
    ):
        raise ValueError("Invalid MySQL public_key.pem from the database container")
    return key + "\n"


def control(cmd, meta, active):
    if cmd == "worker" and "jobs" not in active:
        raise ValueError("Enable jobs first")
    if not meta["docker"]:
        if cmd not in QUALITY and cmd not in RUNTIME:
            raise ValueError("This command needs Docker mode. Use arx serve for local development")
        subprocess.run(
            ["uv", "run", "--locked", "--extra", "dev", *(QUALITY | RUNTIME)[cmd]], check=True
        )
        return
    base = docker_command()
    env = os.environ.copy()
    env.pop("ARX_MYSQL_PEM", None)

    def dc(*args, capture=False):
        return subprocess.run(
            [*base, *args],
            check=True,
            env=env,
            text=True,
            stdout=subprocess.PIPE if capture else None,
        ).stdout

    if cmd in QUALITY:
        dc(
            "run",
            "--build",
            "--rm",
            "--no-deps",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "tools",
            *QUALITY[cmd],
        )
        return
    if cmd in ("down", "status", "logs", "restart"):
        dc(
            "--profile",
            "jobs",
            *{
                "down": ["down"],
                "status": ["ps", "-a"],
                "logs": ["logs", "--tail", "100"],
                "restart": ["down"],
            }[cmd],
        )
        if cmd != "restart":
            return
    dc("up", "-d", "--wait", "db")
    if meta["db"] == "mysql":
        key = dc("exec", "-T", "db", "cat", "/var/lib/mysql/public_key.pem", capture=True)
        env["ARX_MYSQL_PEM"] = mysql_public_key(key)
    if cmd == "worker":
        dc("up", "-d", "--build", "--wait", "worker")
        return
    dc("run", "--rm", "--build", "--no-deps", "api", *RUNTIME["migrate"])
    if cmd == "migrate":
        return
    if "jobs" not in active:
        dc("--profile", "jobs", "stop", "worker")
    dc("up", "-d", "--build", "--wait", "api", *(["worker"] if "jobs" in active else []))
    address = dc("port", "api", "8000", capture=True).strip()
    print(f"http://{address}/docs")
    if cmd == "serve":
        dc("logs", "-f", "api")


def execute(a, initialize):
    cmd = a.command
    if cmd in ("update:check", "self-update", "uninstall"):
        return manage(a, VERSION)
    if cmd.startswith("core:"):
        core.manage(a)
        return 0
    if cmd == "version":
        if core.CONFIG.is_file():
            import tomllib

            cfg = tomllib.loads(core.PY.read_text())["project"]
            print(
                "CLI",
                VERSION,
                "Core",
                core.read_state()["core"],
                "Project",
                cfg["name"],
                cfg["version"],
            )
        else:
            print("ArxMod", VERSION)
    elif cmd == "new":
        scaffold(a, initialize)
    else:
        if not META.is_file():
            raise ValueError("Run from an arx new project")
        meta = json.loads(META.read_text())
        if (
            not isinstance(meta, dict)
            or meta.get("db") not in BACKENDS
            or meta.get("preset") not in PRESETS
            or not isinstance(meta.get("docker"), bool)
            or not re.fullmatch("[a-z][a-z0-9-]*", str(meta.get("name", "")))
        ):
            raise ValueError("Invalid .arx.json")
        if core.CONFIG.is_file() and cmd in (
            "up",
            "restart",
            "setup",
            "worker",
            "serve",
            "migrate",
            "test",
        ):
            core.read_state()
        if needs_runtime(a):
            launcher = str(Path(sys.argv[0]).resolve())
            run = ["python", "/tmp/launcher.pyz" if meta["docker"] else launcher, *sys.argv[1:]]
            prefix = (
                [
                    *docker_command(),
                    "run",
                    "--build",
                    "--rm",
                    "--no-deps",
                    "--user",
                    f"{os.getuid()}:{os.getgid()}",
                    "-v",
                    launcher + ":/tmp/launcher.pyz:ro",
                    "-e",
                    "ARX_IN_RUNTIME=1",
                    "-e",
                    "PYTHONPATH=/src",
                    "tools",
                ]
                if meta["docker"]
                else ["uv", "run", "--locked"]
            )
            subprocess.run([*prefix, *run], check=True, env={**os.environ, "ARX_IN_RUNTIME": "1"})
            return 0
        if cmd == "setup":
            setup(meta)
            if not meta["docker"]:
                install(meta)
            return 0
        if cmd in ("down", "status", "logs"):
            control(cmd, meta, set())
            return 0
        raw, active = features()
        if cmd == "config:show":
            print(
                json.dumps(
                    {k: meta[k] for k in ("name", "db", "preset", "docker")}
                    | {"features": sorted(active)},
                    indent=2,
                )
            )
        elif cmd == "feature:list":
            for flag in FLAGS:
                print(flag, "on" if flag in active else "off")
        elif cmd.startswith("feature:"):
            change(cmd, a.feature, raw, active)
        else:
            control(cmd, meta, active)
    return 0
