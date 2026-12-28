# Optional features in 0.4.0

[فارسی](fa/EXTENSIONS.md) · [Home](../README.md)

All built-ins ship with the core and are off by default. Edit .env and restart API and worker together. The example uses a service token for one hour. Generate it in a private terminal, store the token securely and copy only its digest and expiration into the configuration. Never commit the token.

```bash
python -c 'import secrets,hashlib,time; t=secrets.token_urlsafe(32); print(t,hashlib.sha256(t.encode()).hexdigest(),int(time.time())+3600)'
```

```dotenv
FEATURES=["auth","rbac","tenancy","events","jobs","scheduler"]
AUTH_TOKENS={"REPLACE_DIGEST":{"subject":"service","tenant":"org1","roles":["writer"],"expires_at":REPLACE_UNIX_SECONDS}}
ROLE_PERMISSIONS={"writer":["records.write"]}
QUEUE_PATH=arx-jobs.sqlite3
```

Replace both placeholders. Send Authorization: Bearer TOKEN over HTTPS. Remove a fingerprint and restart to revoke it. Use high entropy ASCII tokens, 32–512 characters. This provider handles fixed service identities. Interactive login, password reset and refresh sessions remain application concerns. Both tenancy and rbac require auth. Add Depends(require_permission("records.write")) to each write endpoint requiring that permission. Generated CRUD does not infer a permission policy.

## Tenant boundaries

Each token selects one tenant. Client headers cannot select another. All module routes including public routes require authentication in this mode. Health and schema routes remain separate. Use storage="store" or "none" in module.py (set Module.storage for installed extensions). Native and unspecified storage fail startup. Use app.state.store only. Store keys use a tenant-specific digest. Old data stays outside that namespace. Back up, assign ownership and explicitly migrate records before switching live systems. Never mix scoped and unscoped deployments on one database or queue. This is application-level isolation on shared storage. Direct database access, independent clients and custom code require separate controls. Use only trusted modules.

## Events, jobs and schedules

Register async handlers inside a module lifespan. Run the same module set in API and worker. Example for the flags above, attached via Module(lifespan=setup, ...).

```python
from contextlib import asynccontextmanager


@asynccontextmanager
async def setup(app):
    async def refresh(payload):
        await app.state.store.put("summary", payload["value"])

    async def queue_refresh(payload):
        await app.state.jobs.enqueue("reports.refresh", payload, delay=1)

    app.state.jobs.register("reports.refresh", refresh)
    app.state.events.subscribe("reports.changed", queue_refresh)
    app.state.jobs.every("org1-summary", "reports.refresh", 3600, {"value": "daily"}, scope="org1")
    yield
```

Inside a module endpoint call `await request.app.state.events.publish("reports.changed", {"value": "updated"})`. Listeners run sequentially in the same process. Exceptions propagate and stop delivery. There is no replay or distributed delivery. Queued work persists JSON and tenant context, not permissions. Recheck permissions for sensitive work. Make jobs safe to repeat.

Start a separate Linux process with `python -m kernel.worker`. Use a private local SQLite file shared on one host (SQLite 3.35+). Jobs time out after 60 seconds with cooperative cancellation, leases expire after 90 seconds, and normal failures retry after 2 and 4 seconds. After three attempts inspect jobs with failed=1 in SQLite and investigate before replaying. Successful rows are deleted. The scheduler requires jobs. Each unique schedule runs at the first worker poll then at fixed intervals, skipping missed intervals. Use a unique key per tenant. Omit scope without tenancy. No distributed broker or multi-host queue is provided.

## Installed extensions

In a trusted package expose a Module instance named analytics via the following pyproject.toml entry. Install the package with `uv add /path/to/analytics`, commit the lockfile and set `ENABLED_EXTENSIONS=["analytics"]`. For container builds use a dependency available during image build. Names must match the Module name. Plugins may depend on local modules and other selected plugins. Keep local module dependencies local. Ship any schema revisions in the host migration tree. Run `arx doctor` before deployment.

```toml
[project.entry-points."arxmod.extensions"]
analytics = "analytics.plugin:module"
```

## Single-host deployment

Provide a private .env with a reachable external DATABASE_URL. Configure TLS at a reverse proxy, restrict schema access and back up the primary database and queue volume. Run `docker compose -f compose.production.yml --profile jobs up -d --build` with jobs enabled, otherwise omit the profile. Check `docker compose -f compose.production.yml --profile jobs ps` and /ready. Watch worker logs and failed rows separately. Test restore and rollback in staging before production. Stop workers before changing queue settings. Never remove the queue volume during an upgrade.
