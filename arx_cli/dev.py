"""Development only. Database ports stay private."""

import json
import secrets

BACKENDS = {
    "postgresql": (
        "postgres:16",
        "/var/lib/postgresql/data",
        ["pg_isready", "-h", "127.0.0.1", "-U", "app", "-d", "app"],
    ),
    "mysql": ("mysql:8.0", "/var/lib/mysql", ["mysqladmin", "ping", "-h", "127.0.0.1"]),
    "mongodb": (
        "mongo:7",
        "/data/db",
        ["mongosh", "--quiet", "--eval", "db.adminCommand({ping:1})"],
    ),
    "redis": ("redis:7", "/data", ["redis-cli", "ping"]),
}


def credentials(db, docker):
    host = "db" if docker else "127.0.0.1"
    password = secrets.token_hex(24)
    user = f"app:{password}@" if docker and db != "redis" else ""
    if docker and db == "redis":
        user = f":{password}@"
    path = {"redis": "0", "mongodb": "app?authSource=admin"}.get(db, "app")
    url = f"{db}://{user}{host}/{path}"
    values = {
        "postgresql": f"POSTGRES_USER=app\nPOSTGRES_DB=app\nPOSTGRES_PASSWORD={password}",
        "mysql": f"MYSQL_USER=app\nMYSQL_DATABASE=app\nMYSQL_PASSWORD={password}\nMYSQL_ROOT_PASSWORD={secrets.token_hex(24)}",
        "mongodb": f"MONGO_INITDB_ROOT_USERNAME=app\nMONGO_INITDB_ROOT_PASSWORD={password}",
        "redis": f"REDISCLI_AUTH={password}",
    }
    return url, values[db] + "\n"


def compose(db):
    image, path, probe = BACKENDS[db]
    runtime = {
        "build": ".",
        "env_file": [".env"],
        "environment": {
            "SERVICES_PATH": "/var/lib/arxmod/services.sqlite3",
            "QUEUE_PATH": "/var/lib/arxmod/jobs.sqlite3",
            "MYSQL_SERVER_PUBLIC_KEY": "${ARX_MYSQL_PEM:-}",
        }
        if db == "mysql"
        else {
            "SERVICES_PATH": "/var/lib/arxmod/services.sqlite3",
            "QUEUE_PATH": "/var/lib/arxmod/jobs.sqlite3",
        },
        "volumes": ["state:/var/lib/arxmod", "./modules:/app/modules:ro"],
        "depends_on": {"db": {"condition": "service_healthy"}},
    }
    services: dict[str, dict[str, object]] = {
        "db": {
            "image": image,
            "env_file": [".env.db"],
            "volumes": [f"database:{path}"],
            "healthcheck": {
                "test": ["CMD", *probe],
                "interval": "5s",
                "timeout": "8s",
                "retries": 180,
            },
        },
        "api": {
            **runtime,
            "ports": ["127.0.0.1::8000"],
            "healthcheck": {
                "test": [
                    "CMD",
                    "python",
                    "-c",
                    "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=6)",
                ],
                "interval": "5s",
                "timeout": "8s",
                "start_period": "120s",
                "retries": 12,
            },
        },
        "worker": {
            **runtime,
            "profiles": ["jobs"],
            "command": ["python", "-m", "kernel.worker"],
            "stop_grace_period": "75s",
        },
        "tools": {
            "profiles": ["tools"],
            "build": {"context": ".", "dockerfile": "Dockerfile.tools"},
            "working_dir": "/src",
            "volumes": [".:/src"],
            "environment": {"HOME": "/tmp", "PYTHONDONTWRITEBYTECODE": "1"},
        },
    }
    if db == "redis":
        services["db"]["command"] = [
            "sh",
            "-ec",
            'exec redis-server --appendonly yes --requirepass "$$REDISCLI_AUTH"',
        ]
    return (
        json.dumps({"services": services, "volumes": {"state": {}, "database": {}}}, indent=2)
        + "\n"
    )


TOOLS = """FROM python:3.12-slim
WORKDIR /tools
RUN python -m pip install --timeout 120 --retries 5 uv==0.13.15
COPY vendor vendor
COPY pyproject.toml uv.lock README.md ./
RUN UV_HTTP_TIMEOUT=120 uv sync --frozen --extra dev --extra telemetry --no-install-project
ENV PATH="/tools/.venv/bin:$PATH"
"""
