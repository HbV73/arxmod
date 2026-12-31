# ArxMod 0.5.1

A modular FastAPI application kernel with configurable asynchronous persistence, module discovery and development tooling.

ArxMod starts with an empty business-module directory. It provides HTTP conventions, lifecycle management, persistence adapters, security extension points and a CLI for building modules. PostgreSQL is the default storage engine. MySQL, MongoDB and Redis are supported through configuration and adapters.

Optional service authentication, role permissions, shared-store tenancy, local events, durable single-host jobs and interval schedules are disabled by default. See [configuration](docs/EXTENSIONS.md) and [راهنمای فارسی](docs/fa/EXTENSIONS.md).

## Start a new product with 0.5.1

Build the standalone launcher from this checkout with Python 3.11+ or use the release archive. Git and Docker Compose v2 are the default tools. [Full instructions](docs/START.md) · [راهنمای فارسی ساخت پروژه](docs/fa/START.md)

```bash
python3 build_cli.py
install -Dm755 dist/arx-0.5.1.pyz "$HOME/.local/bin/arx"
export PATH="$HOME/.local/bin:$PATH"
cd ..
arx new arxflow --preset saas
cd arxflow
arx up
```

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
