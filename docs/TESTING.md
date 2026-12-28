# Testing, CI and troubleshooting

[فارسی](fa/TESTING.md) · [Home](../README.md)

## Local quality gate

```bash
uv sync --locked --extra dev --extra telemetry
source .venv/bin/activate
arx module:validate
arx doctor
ruff check .
ruff format --check .
mypy kernel modules api_server arx_cli
pytest -q
```

| Suite | Coverage |
| --- | --- |
| tests/test_kernel.py | Configuration, storage factory selection, lifecycle rollback/cleanup, headers, typed responses, authorization rejection, validation and health |
| tests/test_architecture.py | Kernel independence, module discovery and static layer imports |
| tests/test_cli.py | Init, invalid names/schema, dry run, no overwrite/symlink, templates, components, graph, validator failures and doctor compatibility |
| modules/NAME/tests/ | Generated service unit test + isolated API test |
| integration/test_backends.py | Live /ready and portable store read/write/update/delete, Unicode, case sensitivity, concurrent writes and SQL rollback |

Pytest collects tests and modules by default with asyncio_mode auto. Generated tests use AsyncMock and a separate FastAPI instance, not the full runtime auth layer or live DB. Write additional tests using create_app(settings, extensions=..., factory=...) and TestClient for auth, permissions and lifecycle. Use unique namespace keys and independent fixtures; do not make test order a requirement. Test body validation, missing record, duplicate retries, permission/ownership denials and concurrent writes.

## Real engines

Provision disposable local servers and credentials first. Run one command at a time with the appropriate server running. The integration fixture accepts only localhost or 127.0.0.1, arxmod_test for SQL/Mongo and logical DB /15 for redis, with no URL query/fragment. The fixture uses TEST_DATABASE_URL, runs SQL upgrade twice and alembic check, then tests readiness and the store. A missing variable is an error. A local name alone does not ensure isolation: use separate credentials and test instances. Do not run these commands against a real tenant or production data.

```bash
TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:5432/arxmod_test pytest -q integration
TEST_DATABASE_URL=mysql://arxmod:test@127.0.0.1:3306/arxmod_test pytest -q integration
TEST_DATABASE_URL=mongodb://127.0.0.1:27017/arxmod_test pytest -q integration
TEST_DATABASE_URL=redis://127.0.0.1:6379/15 pytest -q integration
```

Credentials correspond to the CI service configuration; adapt to your own disposable servers. These integration tests write/delete test keys and migrate SQL, so never use important data. They validate the portable contract, not all generated CRUD endpoints or every native feature. Extend for your module adapters.

## CI

.github/workflows/ci.yml runs on push and pull_request using Ubuntu and Python 3.12. It provisions PostgreSQL 16, MySQL 8.0, Mongo 7 and Redis 7. It installs the locked dev/telemetry dependencies, runs Ruff formatting and lint, Mypy, CLI validation, doctor, default pytest and four explicit integration invocations. CI has read-only contents permission. It does not publish or deploy.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| arx: command not found | Run uv sync --locked --extra dev and activate .venv or use uv run --locked arx |
| Run from an ArxMod source root | cd to the directory containing pyproject.toml and kernel/modules/registry.py |
| Existing file / symlink | Choose another name or manually review Git changes; generator has no overwrite flag |
| Missing dependency, cycle | Fix manifest tuples and ENABLED_MODULES, then validate |
| requires sql/mongo/redis | Use compatible DATABASE_URL and enabled modules; store is portable |
| /docs loads but /ready returns 503 | Check host, credentials, database name, TLS, timeout and for SQL the base table/migration |
| 401 on generated route | Install correctly wired identity provider or use a controlled public demo |
| 403 | Principal lacks exact permission; check policy |
| 422 | Verify required typed fields, key pattern, JSON payload size |
| Multiple Alembic heads | Review revisions and merge deliberately, then generate again |
| Migration raises NotImplementedError | Complete generated manual revision first |
| pytest cannot connect | Use local disposable service and explicit TEST_DATABASE_URL |
| Git patch fails | Verify project version and diff, avoid forcing application |

## Evidence

The original 0.3.0 delivery had 45 passing default tests and zero Mypy/Ruff errors in the isolated verification environment. Separate generated-module smoke tests used all four real engines. This is historical verification, not a guarantee of current local CI or production readiness. Re-run the quality gates after modifications.
