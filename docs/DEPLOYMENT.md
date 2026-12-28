# Deployment and observability

This guide describes default behavior. See [optional features](EXTENSIONS.md) for changes to authentication, storage access and background processing.

[فارسی](fa/DEPLOYMENT.md) · [Home](../README.md)

## Local development

Use an existing isolated database; configure DATABASE_URL in .env. With Python 3.11+:

```bash
uv sync --locked --extra dev
source .venv/bin/activate
arx doctor
python -m kernel.migrate
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

python -m api_server also starts Uvicorn, binding 0.0.0.0:8000 without reload. Restrict access when using it. In another terminal:

```bash
curl -i http://127.0.0.1:8000/live
curl -i http://127.0.0.1:8000/ready
```

Liveness returns 200 with a default ApiResponse[None]. Readiness returns 200 with data.db=ok or 503/status=false/message=Unavailable/data.db=error. SQL probes arxmod_records without reading records; Mongo/Redis ping their service. Readiness does not prove write permissions or every module table.

## Compose configurations

Bundled local PostgreSQL:

```bash
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
docker compose -f compose.postgres.yml up --build
docker compose -f compose.postgres.yml ps -a
```

This config creates postgres:16 with volume pgdata and healthcheck. The migrate service runs after database health and the API starts only after migration succeeds. The configured URL uses db:5432. Retain the same password for subsequent use of the existing volume. Use a new development volume for unrelated data.

External PostgreSQL/MySQL/Mongo/Redis:

```bash
# Set DATABASE_URL and other required settings in .env first.
docker compose up --build
docker compose ps -a
```

docker-compose.yml uses .env for migrate and api containers. It does not provision the external database. Services must have a reachable hostname/network route; host localhost is not container localhost. Both configs bind host port 8000 to 127.0.0.1 and run migration as a one-shot step. A successful migrate container exits normally. Build image uses Python 3.12-slim, uv 0.13.15, frozen dependencies, non-editable install and app user. The Dockerfile does not copy full documentation/tests or install dev or telemetry extras; run generator and tests from the development source root.

## Observability

Structlog emits JSON to stdout with UTC ISO timestamp and log level, and the request middleware binds request_id using contextvars. The generic exception handler logs the exception class rather than input. Correlate with X-Request-Id and configure access logs, metrics and log redaction in the deployment. OpenTelemetry is opt-in:

```bash
uv sync --locked --extra telemetry
source .venv/bin/activate
export OTEL_SERVICE_NAME=arxmod-api
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

Point the endpoint at an existing approved OTLP HTTP receiver. The app installs a global tracer provider with batch exporter and FastAPI instrumentation when the endpoint is nonempty. No explicit SQL instrumentation or metrics exporter is configured here. Telemetry reads these settings from process environment, not Settings. Default Docker image omits telemetry extras; adapt build before enabling this in containers. Review span contents and exporter lifecycle before enabling in production.

## Deployment checklist

- Build from a reviewed commit and locked dependencies; establish staging test gates.
- Configure explicit production URL, restricted CORS, authentication, permission/tenant policies and secrets outside Git.
- Back up data and confirm schema version. Run reviewed SQL migrations once per deployment outside worker startup. For NoSQL, plan application-level schema upgrades.
- Start API replicas only after the migration step succeeds. Route traffic based on /ready; use /live for process probing. Set worker count with database pool budget (pool size is per process/backend), timeouts and CPU/memory constraints.
- Configure TLS termination, rate limits, audit logging, backups, alerts and access to operational endpoints on the infrastructure.
- For rollback, prefer tested compatible application releases. Schema rollback is a separate reviewed action and may lose data. No automatic reverse migration is performed.
- Validate on target host. Compose and GitHub workflow definitions were inspected; this documentation-only delivery does not certify running Docker or hosted CI.

Source: Dockerfile, compose.postgres.yml, docker-compose.yml, api_server/__main__.py, kernel/app.py, kernel/observability.py.
