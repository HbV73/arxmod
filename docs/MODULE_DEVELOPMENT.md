# Module development and practical examples

This guide describes default behavior. See [optional features](EXTENSIONS.md) for changes to authentication, storage access and background processing.

[فارسی](fa/MODULE_DEVELOPMENT.md) · [Home](../README.md)

## Choose a template

Start with a lightweight module for simple features. Use domain when business invariants justify a layer, and integration for an external service boundary. Native SQL is suitable for custom relational queries; store gives the portable single-key contract. The generator is a starting point for application behavior, with explicit stubs for component generation.

## Example 1: a portable contacts module

Use a fresh development project and isolated database. For this demonstration only, expose the router publicly and bind the app to localhost.

```bash
arx make:module demo_contacts --storage store --crud --public --dry-run
cat >/tmp/demo-contacts.json <<'JSON'
{"name":"str","active":"bool"}
JSON
arx make:module demo_contacts --storage store --schema /tmp/demo-contacts.json --public
arx module:validate demo_contacts
pytest -q modules/demo_contacts
python -m kernel.migrate
uvicorn api_server:app --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
URL=http://127.0.0.1:8000/api/v1/demo_contacts
curl -i -X POST "$URL" -H 'Content-Type: application/json' -d '{"name":"Vahid","active":true}'
curl -i -X PUT "$URL/demo1" -H 'Content-Type: application/json' -d '{"name":"سلام","active":true}'
curl -i "$URL/demo1"
curl -i -X DELETE "$URL/demo1"
curl -i "$URL/demo1"
```

Expected statuses 201, 200, 200, 200, 404. POST returns a separate random key; remove that demo record using its returned data.key if needed. PUT/GET share the key demo1. Remove the entire demo project after use, or make the module private and replace the example business logic before production. Run the same sequence against a different configured empty engine to test portability. The data recorded in one engine will not appear in the other.

The generated store layout is:

```text
modules/demo_contacts/
  __init__.py
  module.py
  public.py
  application/
    dto.py
    ports.py
    service.py
  infrastructure/
    repository.py
  http/
    schemas.py
    controllers.py
    deps.py
    routes.py
  tests/
    test_service.py
    test_api.py
  README.md
```

Subpackages also have __init__.py. module.py exports the Module, public.py re-exports Record, dto.py contains the typed Pydantic record, ports.py declares async operations, service.py serializes/deserializes JSON and controls maximum payload size. Repository prefixes keys. HTTP schemas re-export Record. deps.py wires Adapter, Service and Controller. The tests use fakes and an isolated router.

## Example 2: domain feature with native SQL

```bash
arx make:module invoices --type domain --storage sql --crud
arx module:validate invoices
alembic heads
alembic upgrade head --sql
pytest -q modules/invoices
```

Review the generated model table and immutable revision, then apply on the intended development database with python -m kernel.migrate. Native SQL startup rejects other backends. The generated domain Record lives in domain/entities.py and is re-exported by application/dto.py. Add real business behavior, e.g. invoice state transitions, currency and ownership, before using this for accounting. Model component generation adds a standalone ORM model; register it via load_models and create reviewed schema revision. For atomic writes across repositories, design an explicit use case and share SQL.transaction()'s session.

## Example 3: integration without persistence

```bash
arx make:module notifications --type integration --storage none --depends invoices
arx module:graph
pytest -q modules/notifications
```

The generated gateway is a Protocol with async exchange(message) -> str. Inject a real authenticated HTTP transport into ClientAdapter. For example, inside a test:

```python
from modules.notifications.application.gateway import dispatch
from modules.notifications.infrastructure.client import ClientAdapter


async def fake_transport(message: str) -> str:
    return f"accepted:{message}"


async def test_notification():
    assert await dispatch(ClientAdapter(fake_transport), "demo") == "accepted:demo"
```

In production design timeout, retry, authentication, rate limiting, idempotency and error mapping in the transport. The generated ping endpoint is independent of gateway dispatch. Expose a use case through a private route when actual behavior exists.

## Dependency injection and custom modules

For a hand-written module, create modules/example/__init__.py and module.py. This minimal local example uses the portable store directly.

```python
from typing import Annotated

from fastapi import APIRouter, Depends

from kernel.http.deps import get_store
from kernel.http.response import ApiResponse
from kernel.modules.registry import Module
from kernel.persistence.ports import Store

router = APIRouter(prefix="/example")


@router.get("/record")
async def read(store: Annotated[Store, Depends(get_store)]) -> ApiResponse[str]:
    return ApiResponse[str](data=await store.get("example:1"))


module = Module(name="example", router=router)
```

For nontrivial features use a Repository Protocol and inject it into Service; use HTTP dependency as composition root. Keep public.py stable and declare other modules in the manifest. Example: notifications depends on invoices and should import only modules.invoices.public. Module lifespans can register services with AsyncExitStack-compatible async context managers. Close external clients in finally. See [Architecture](ARCHITECTURE.md).

## Development checklist

1. Decide template/storage and dependencies; preview with --dry-run.
2. Generate, inspect files and commit the scaffolding with the feature.
3. Add domain invariants, validation, contracts, DTOs and adapter behavior.
4. Implement authentication, permission and ownership checks on every relevant operation.
5. Review migrations, add tests for rollback, concurrency, failures and negative security cases.
6. Run validation, doctor, Ruff, Mypy and tests; verify /ready against isolated real storage.
7. Deploy separately from migrations, using the [deployment guide](DEPLOYMENT.md).

Generated scaffolding has no automatic tenant scope, search, authorization policy or background jobs. Do not edit the kernel to implement business-specific behavior.
