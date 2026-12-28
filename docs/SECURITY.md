# Security and identity extension

This guide describes default behavior. See [optional features](EXTENSIONS.md) for changes to authentication, storage access and background processing.

[فارسی](fa/SECURITY.md) · [Home](../README.md)

## Implemented controls

Private module routers receive Depends(require_principal) by default. Without a provider or when it returns None, the response is HTTP 401 with WWW-Authenticate: Bearer. Principal is a frozen dataclass with subject: str and permissions: frozenset[str]. require_permission(code) checks exact membership and otherwise raises 403. There is no implicit admin bypass. The entire router becomes public only with Module(public=True). Existing health and OpenAPI routes are outside that restriction.

```python
from fastapi import APIRouter, Depends

from kernel.security import require_permission

router = APIRouter(prefix="/reports")


@router.get("", dependencies=[Depends(require_permission("reports.read"))])
async def reports():
    return {"reports": []}
```

Initialize a trusted identity provider during the auth module's lifespan. The callable receives Request and returns Principal or None. Its implementation must verify credentials and fetch permissions from a trusted source. The following wiring example expects verify to be supplied by your real auth adapter.

```python
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request

from kernel.security import Principal


def identity_lifespan(verify: Callable[[Request], Awaitable[Principal | None]]):
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.authenticate = verify
        try:
            yield
        finally:
            app.state.authenticate = None

    return lifespan
```

Pass identity_lifespan(verified_provider) as the identity Module's lifespan and declare that module as a dependency of consumers that need its startup. Avoid trusting arbitrary user headers or raw token contents. For tests inject a fake provider explicitly on a TestClient app. Production requires a real provider.

## Configuration and risks

- CORS defaults to an empty list. Allow only specific origins using a JSON list, e.g. `CORS_ORIGINS=["https://app.example.org"]`. The app adds CORS middleware only when the list is nonempty; credentials are not enabled. Allowed methods are GET, POST, PUT, PATCH, DELETE; allowed request headers include Authorization, Content-Type and X-Request-Id. CORS is not an authorization boundary.
- Configure TLS, secret storage, least-privilege database credentials and separate migration credentials. The app masks DATABASE_URL in normal settings display, but third-party exception/logging systems must be configured separately.
- Request validation strips raw input and reports location/type. The generic handler returns a sanitized 500. Avoid putting secrets in HTTPException details, logs, traces and correlation IDs. Restrict or hide docs/readiness endpoints at a trusted gateway as appropriate.
- Generated private CRUD only requires authentication. Add per-operation permission checks, record ownership/tenant filtering, role delegation constraints, audit trails, abuse limits and negative tests before production. Public generated CRUD is for controlled demonstrations only.

## Not included in this release

No JWT issuing/verification, refresh-token lifecycle, password hashing, user administration, session revocation, rate limiter, secrets manager or audit log implementations are shipped. Add them as product-owned extensions. For shared SaaS deployment, tenant context must be verified server-side and enforced on every storage operation; namespace labels alone are insufficient. Keep the kernel fail-closed and use a security review before public rollout.

Source: kernel/security/__init__.py, kernel/app.py, kernel/config.py, kernel/http/error_handlers.py and middleware.py.
