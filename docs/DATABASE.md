# Configuration, persistence and migrations

[Core lifecycle and migration ownership](CORE.md) · In generated products kernel paths refer to the installed wheel. Use `arx migrate` for both SQL histories.

This guide describes default behavior. See [optional features](EXTENSIONS.md) for changes to authentication, storage access and background processing.

[فارسی](fa/DATABASE.md) · [Home](../README.md)

Settings reads .env and environment variables (environment takes precedence). Unknown fields are ignored. One backend is selected per app instance using the URL scheme. There is no automatic data replication or migration between engines.

| Setting | Default | Accepted values |
| --- | --- | --- |
| ENVIRONMENT | development | development, testing, production |
| DATABASE_URL | postgresql://localhost:5432/arxmod | schemes below; host required; database path required except Redis |
| DB_TIMEOUT | 5 | 1–120 seconds |
| DB_POOL_SIZE | 10 | integer 1–500 |
| CORS_ORIGINS | [] | JSON list of exact http(s) origins without path, query, credentials or wildcard |
| LOG_LEVEL | INFO | DEBUG, INFO, WARNING, ERROR |
| ENABLED_MODULES | unset / None | JSON array of module names; [] disables all |
| API_VERSION_HEADER | v1 | only v1 |

Production requires explicit DATABASE_URL. SecretStr masks the configured URL in normal settings representations. Supply proper passwords, access privileges and TLS options at deployment time. Percent-encode reserved characters in credentials. Configure .env locally and do not commit it.

## Connection examples

| Backend | Example DATABASE_URL | Driver |
| --- | --- | --- |
| PostgreSQL | `postgresql://user:password@localhost:5432/arxmod` | psycopg 3 async |
| MySQL | `mysql://user:password@localhost:3306/arxmod` | asyncmy |
| MongoDB | `mongodb://user:password@localhost:27017/arxmod?authSource=admin` | PyMongo AsyncMongoClient |
| Redis | `redis://:password@localhost:6379/0` | redis.asyncio |

Also accepted: postgresql+psycopg, mysql+asyncmy, mongodb+srv, rediss. For Docker use the relevant service DNS name, since localhost inside a container refers to that container. Ensure databases and users exist before starting. Change the URL, prepare schema if applicable, and restart the API.

## Portable Store

```python
from kernel.persistence.ports import Store


async def round_trip(store: Store) -> str | None:
    await store.put("demo:1", "سلام")
    return await store.get("demo:1")
```

Through kernel/http/deps.py:get_store or app.state.store, PortableStore validates ASCII keys of length 1–160 matching [a-zA-Z0-9._:-] and UTF-8 text up to 60000 bytes with no NUL. Empty strings are valid. put replaces a value atomically at key level, get returns None for absence, and delete returns bool. There is no portable scan, TTL, compare-and-swap, relational query or multi-key transaction.

| Storage | Physical mapping |
| --- | --- |
| Portable SQL | arxmod_records: record_key PK, payload TEXT |
| Portable Mongo | arxmod_records collection: _id and payload |
| Portable Redis | arxmod:KEY string |
| Generated store | module-prefixed portable keys NAME:KEY |
| Generated sql | mod_NAME table: id String(96) PK, payload TEXT |
| Generated mongo | mod_NAME collection: _id and JSON text payload |
| Generated redis | arxmod:mod:NAME:KEY string |

Generated native adapters need corresponding backend. SQL and NoSQL modules with incompatible storage cannot run together in one app instance. Enable only compatible modules and their dependencies. Arbitrary relational or document queries require custom adapters.

## Native SQL and transactions

SQL creates an async engine with pre-ping, 1800-second recycle, configured pool size, zero overflow, pool timeout, connect timeout and hidden SQL parameters. Use SQL.sessions() for reads. SQL.transaction() wraps a session transaction and commits on normal exit or rolls back on exception.

```python
from sqlalchemy import insert

from kernel.persistence.sql import SQL, records


async def insert_pair(db: SQL) -> None:
    async with db.transaction() as session:
        await session.execute(insert(records).values(record_key="pair:1", payload="one"))
        await session.execute(insert(records).values(record_key="pair:2", payload="two"))
```

Use a shared session throughout multi-step SQL operations. Portable Store calls and generated repository methods own their own transactions and do not join this session automatically. For multi-record writes refactor the repository to accept the unit-of-work session. MySQL DDL may auto-commit; application rollback does not guarantee rollback of schema changes. The default table definitions use utf8mb4 and utf8mb4_bin on MySQL.

Mongo limits server-selection and operation timeouts and max pool size, requires acknowledged writes and exposes Mongo.client. Redis configures connection/read timeout and maximum connections; RedisStore.client is available for native commands. These clients are closed by lifespan. Redis has no default TTL in the adapters; configure persistence, eviction policy, backup and capacity before storing durable data.

## Migrations

SQL migrations are a separate deployment step. Version 0.3 includes base revision 0001_storage; it is incompatible with the old Route Planner Alembic history.

```bash
alembic heads
alembic history
alembic upgrade head --sql
# Review the SQL and confirm the intended development/staging database first.
python -m kernel.migrate
alembic current
```

kernel.migrate calls upgrade head for SQL and prints a no SQL migrations message for Mongo/Redis. Direct Alembic requires SQL. The offline SQL command uses the selected dialect, while online migrations use an async connection and run_sync. A generated sql module creates a fixed initial revision in alembic/versions and a load_models hook. Revision IDs are random; generate serially so the head remains linear. For custom changes import metadata via load_models and review an autogenerated revision:

```bash
alembic revision --autogenerate -m "add contact index"
```

Alternatively use arx make:migration contacts and implement both functions manually. Review each revision, test upgrade against disposable SQL and plan backups before destructive downgrades. Never import today's ORM model into historical revisions. Online autogeneration ignores reflected tables absent from metadata; it may still propose other destructive changes. ENABLED_MODULES controls loaded metadata, not execution of already existing revision files. Mongo/Redis schema evolution and cross-engine data transfer require product-specific scripts and explicit testing.

Source: kernel/config.py, persistence/{ports,factory,sql,document}.py, kernel/migrate.py, alembic/env.py, alembic/versions/0001_storage.py.

## MySQL 8 authentication

For error 2061 on an isolated local test network, set MYSQL_SERVER_PUBLIC_KEY to the trusted server RSA public key in PEM format, including both header lines. For a test container you control, use `export MYSQL_SERVER_PUBLIC_KEY="$(docker exec NAME cat /var/lib/mysql/public_key.pem)"` before running migrations and the API. Refresh it after server key rotation. This protects password exchange only. Use verified TLS for production traffic. Do not enable automatic key retrieval from an unverified endpoint.
