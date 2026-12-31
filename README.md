# ArxMod 0.6.1

A modular FastAPI application kernel with configurable asynchronous persistence, module discovery and development tooling.

ArxMod starts with an empty business-module directory. It provides HTTP conventions, lifecycle management, persistence adapters, security extension points and a CLI for building modules. PostgreSQL is the default storage engine. MySQL, MongoDB and Redis are supported through configuration and adapters.

Optional service authentication, role permissions, shared-store tenancy, local events, durable single-host jobs and interval schedules are disabled by default. See [configuration](docs/EXTENSIONS.md) and [راهنمای فارسی](docs/fa/EXTENSIONS.md).

## Independent core in 0.6.0

New products pin arxmod-core in pyproject.toml, arx.toml and uv.lock. Commit vendor/*.whl with the project. The CLI bundles a starter template and the initial wheel. The generated application has no editable kernel or CLI directory. Use `arx core:version` to see the pin, `arx core:check` to compare releases, and review the [upgrade and rollback guide](docs/CORE.md) or [راهنمای فارسی هسته](docs/fa/CORE.md) before upgrading. Existing 0.5.x applications need a separate migration plan.

## Install the CLI from GitHub Releases

Linux or WSL with Bash, Python 3.11+ and curl. Git and Docker Compose v2 are used by the default starter. No host uv or clone is required. Run as your normal development user.

```bash
curl -qfsSL --proto '=https' --proto-redir '=https' https://github.com/HbV73/arxmod/releases/latest/download/install.sh | bash
export PATH="$HOME/.local/bin:$PATH"
arx version
arx new arxflow --preset saas
cd arxflow
arx up
```

[Downloads](https://github.com/HbV73/arxmod/releases) · [Installation and updates](docs/START.md) · [نصب و مدیریت نسخه‌ها](docs/fa/START.md)

### Publish from the framework repository

Run `python3 build_cli.py` to build local files under dist. Push the reviewed commit to main, then tag that commit with the exact version, e.g. `git tag -a v0.6.1 -m "ArxMod 0.6.1"` followed by `git push origin refs/tags/v0.6.1`. Pushing main alone does not publish. The release workflow checks tag consistency, calls CI and the four Docker starter jobs, then builds and uploads the versioned archive, arx.pyz, the core wheel, SHA256SUMS and install.sh. Only the publish job requests contents write access. Restrict release tags to maintainers. Public unattended downloads require a publicly readable release. The archive contains framework source. Forks must adjust the repository URLs before publishing.

## New in 0.5.0

User accounts, rotating sessions, cache, small file storage, HTTP audit, in-app notifications and request limits are opt-in. Read the [services guide](docs/SERVICES.md) or [راهنمای خدمات عمومی](docs/fa/SERVICES.md). These features use a separate local SQLite file shared on one host. The main storage driver remains configurable.

## Run the framework from source

Requirements: Python 3.11+ (CI uses 3.12), uv, and an accessible database. Run these commands from the source root. The database must be new or explicitly compatible with this project's migration history. Version 0.1 databases need a separate migration plan.

```bash
uv sync --locked --extra dev
source .venv/bin/activate
cp -n .env.example .env
```

Set `DATABASE_URL` in `.env` to an existing development database, for example:

```dotenv
DATABASE_URL=postgresql://user:password@localhost:5432/arxmod
```

Replace the example credentials. Then:

```bash
arx doctor
python -m kernel.migrate
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

| Endpoint | Purpose |
| --- | --- |
| `/docs` | Swagger UI |
| `/openapi.json` | OpenAPI contract |
| `/live` | Process liveness |
| `/ready` | Storage readiness (503 when unavailable) |
| `/health` | Alias of readiness |

Alternatively, run local PostgreSQL and the API using Compose. Keep the chosen password for subsequent use of the same volume.

```bash
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
docker compose -f compose.postgres.yml up --build
```

## Generate a module

```bash
arx make:module contacts --type domain --storage store --crud --dry-run
arx make:module contacts --type domain --storage store --crud
arx module:validate
arx module:graph
pytest -q modules/contacts
```

Generated routes require an authentication provider by default. See the [security guide](docs/SECURITY.md) for the contract and the [module development guide](docs/MODULE_DEVELOPMENT.md) for an isolated public demo.

## Documentation

| Topic | English | فارسی |
| --- | --- | --- |
| CLI command reference, options and examples | [CLI](docs/CLI.md) | [CLI فارسی](docs/fa/CLI.md) |
| Architecture and dependency rules | [Architecture](docs/ARCHITECTURE.md) | [معماری](docs/fa/ARCHITECTURE.md) |
| Storage, configuration and migrations | [Database](docs/DATABASE.md) | [دیتابیس](docs/fa/DATABASE.md) |
| Modules, templates, dependency injection and practical examples | [Development](docs/MODULE_DEVELOPMENT.md) | [توسعه ماژول](docs/fa/MODULE_DEVELOPMENT.md) |
| Security and identity integration | [Security](docs/SECURITY.md) | [امنیت](docs/fa/SECURITY.md) |
| Tests, CI and troubleshooting | [Testing](docs/TESTING.md) | [تست](docs/fa/TESTING.md) |
| Deployment and observability | [Deployment](docs/DEPLOYMENT.md) | [استقرار](docs/fa/DEPLOYMENT.md) |

The `arx init` command now includes the bilingual guides, worker and deployment configuration.

## Repository layout

| Path | Responsibility |
| --- | --- |
| `api_server/` | ASGI entry point |
| `kernel/` | App factory, settings, HTTP, security, database adapters and module lifecycle |
| `modules/` | Product-owned modules |
| `arx_cli/` | Development CLI, generators, templates and static validator |
| `alembic/` | SQL schema history |
| `tests/` | Kernel, architecture and CLI checks |
| `integration/` | Real storage contract tests |
| `docs/` | Documentation |

## Quality checks

```bash
arx module:validate
arx doctor
ruff check .
ruff format --check .
mypy kernel modules api_server arx_cli
pytest -q
```

The default suite uses isolated fixtures. Explicit integration tests require disposable local databases. See [Testing](docs/TESTING.md).

## شروع به کار (فارسی)

ArxMod هسته‌ای برای ساخت نرم‌افزار ماژولار با FastAPI است. حالت پیش‌فرض PostgreSQL است و سه موتور دیگر با تنظیم اتصال و Adapter قابل انتخاب‌اند. ابتدا وابستگی‌ها را با uv نصب کنید، فایل تنظیمات را بسازید، دیتابیس توسعه را آماده کنید، Migration را اجرا کنید و برنامه را بالا بیاورید. برای تولید ماژول جدید از CLI و برای کنترل وابستگی‌ها از Validator استفاده کنید. دستورها و توضیح کامل هر قسمت در ستون فارسی جدول مستندات قرار دارند.

تغییر موتور، داده‌های قبلی را منتقل نمی‌کند. برای ماژول‌هایی که از قابلیت اختصاصی یک موتور استفاده می‌کنند، Adapter متناظر لازم است. نسخه ۰٫۳ شامل ماژول آمادهٔ احراز هویت یا چندمستاجری نیست.
