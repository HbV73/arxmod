# Arxmod

> A modular application kernel — FastAPI · MySQL · SQLAlchemy 2 (async) · Alembic · JWT · RBAC

**Arxmod** (Arx + Mod) is a modular monolith kernel for building layered, pluggable FastAPI applications. Currently powering the GWM Route Planner backend.

| Directory | Purpose |
|-----------|---------|
| `kernel/` | Shared infrastructure — HTTP, persistence, security, observability |
| `modules/` | Domain modules (each with layered architecture) |
| `api_server/` | ASGI entry point (`uvicorn api_server:app`) |
| `scripts/` | ETL & admin CLI tools |
| `docs/` | Architecture & development documentation |

## Documentation

- **[Architecture](docs/ARCHITECTURE.md)** — system architecture, kernel internals, dependency flow, security model, deployment
- **[Module Development Guide](docs/MODULE_DEVELOPMENT_GUIDE.md)** — step-by-step guide to building new domain modules
- **[Architecture Terms](docs/ARCHITECTURE_TERMS.md)** — glossary of architectural terms used in this project

## Quick Start (local Python)

```bash
cd backend
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
# Edit .env → set DATABASE_URL to your MySQL instance
alembic upgrade head
uvicorn api_server:app --reload --host 0.0.0.0 --port 8000
```

## Quick Start (Docker)

```bash
cd backend
cp .env.example .env
# Edit .env → DATABASE_URL=mysql+asyncmy://USER:PASS@mysql-hostname:3306/dispatcher
docker network create net  # once, if not exists
docker compose up -d --build
```

Other containers on `net` reach the API at `http://arxmod:8000`.

## Configuration

All settings are loaded from environment variables or `.env` file:

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `mysql+asyncmy://routeplanner:routeplanner@127.0.0.1:3307/dispatcher` | Async SQLAlchemy connection string |
| `JWT_SECRET_KEY` | `change-me-in-production` | HMAC signing key for JWT |
| `ACCESS_TOKEN_TTL_MINUTES` | `15` | Access token lifetime |
| `REFRESH_TOKEN_TTL_DAYS` | `14` | Refresh token lifetime |
| `LOG_LEVEL` | `INFO` | Logging level |
| `API_VERSION_HEADER` | `v1` | X-API-Version response header value |
| `PASSWORD_HASH_ITERATIONS` | `390000` | PBKDF2 iteration count |

## API Endpoints

### Response Contract

All responses (success and error) follow a uniform envelope:

```json
{
  "status": true,
  "message": "ok",
  "data": { ... },
  "code": 200
}
```

See `kernel/http/response.py` for details.

### Available Endpoints

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/health` | — | Health check (DB status + timestamp) |
| `POST` | `/api/v1/auth/login` | — | Login → access + refresh tokens |
| `POST` | `/api/v1/auth/refresh` | — | Refresh access token |
| `POST` | `/api/v1/auth/logout` | — | Revoke refresh token |
| `GET` | `/api/v1/auth/me` | Bearer | Current user info + roles + permissions |
| `GET` | `/api/v1/auth/users` | `auth.manage_users` | List all users |
| `POST` | `/api/v1/auth/users` | `auth.manage_users` | Create user |
| `POST` | `/api/v1/auth/users/{id}/roles` | `auth.manage_users` | Assign role to user |
| `GET` | `/api/v1/auth/roles` | `auth.manage_roles` | List roles |
| `POST` | `/api/v1/auth/roles` | `auth.manage_roles` | Create role |
| `GET` | `/api/v1/auth/permissions` | `auth.manage_roles` | List permissions |
| `POST` | `/api/v1/auth/permissions` | `auth.manage_roles` | Create permission |
| `POST` | `/api/v1/auth/roles/{id}/permissions` | `auth.manage_roles` | Grant permission to role |

> Domain modules (customers, visits, etc.) will add their own endpoints as they are developed. See the [Module Development Guide](docs/MODULE_DEVELOPMENT_GUIDE.md) for how to build new modules.

## Bootstrap First Admin

Create the first admin user via CLI (only works when no users exist):

```bash
# Local:
python scripts/bootstrap_admin.py \
  --username admin@gwm.local \
  --password 'AdminPassword123' \
  --full-name 'System Admin'

# Docker:
docker exec arxmod python scripts/bootstrap_admin.py \
  --username admin@gwm.local \
  --password 'AdminPassword123' \
  --full-name 'System Admin'
```

## ETL from Legacy Desktop SQLite

ETL scripts import data from the legacy desktop9 SQLite `.db` files into MySQL:

```bash
export DATABASE_URL=mysql+asyncmy://routeplanner:routeplanner@127.0.0.1:3307/dispatcher

# Run all ETL scripts in dependency order:
python scripts/etl_sqlite_all_to_mysql.py /path/to/planner.db

# With dry-run:
python scripts/etl_sqlite_all_to_mysql.py /path/to/planner.db --dry-run

# With metric recomputation:
python scripts/etl_sqlite_all_to_mysql.py /path/to/planner.db --recompute-metrics

# Or run individual scripts:
python scripts/etl_sqlite_customers_to_mysql.py /path/to/planner.db
python scripts/etl_sqlite_visits_to_mysql.py /path/to/planner.db
python scripts/etl_sqlite_callins_to_mysql.py /path/to/planner.db
python scripts/etl_sqlite_settings_to_mysql.py /path/to/planner.db
python scripts/etl_sqlite_routes_to_mysql.py /path/to/planner.db
python scripts/etl_sqlite_operational_tasks_to_mysql.py /path/to/planner.db
python scripts/etl_sqlite_customer_metrics_to_mysql.py /path/to/planner.db
```

> **Note:** ETL scripts reference domain module models. They will be updated as modules are rebuilt with the new standardized architecture.

## Tests

```bash
export DATABASE_URL=...
alembic upgrade head
pytest -v
```

## Legacy Desktop Reference

Domain columns and ETL semantics follow **`desktop9/`** (vendored at repo root). The web app does **not** import the desktop tree at runtime — it serves only as the historical specification.
