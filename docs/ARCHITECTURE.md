# Arxmod — Architecture Document

> **Version:** 1.0  
> **Last updated:** 2026-04-01  
> **Stack:** Python 3.11 · FastAPI · SQLAlchemy 2 (async) · MySQL 8 · Alembic · JWT · RBAC

---

## Table of Contents

1. [Overview](#1-overview)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Project Layout](#3-project-layout)
4. [Kernel](#4-kernel)
   - 4.1 [Application Bootstrap](#41-application-bootstrap)
   - 4.2 [Configuration](#42-configuration)
   - 4.3 [Persistence Layer](#43-persistence-layer)
   - 4.4 [HTTP Layer](#44-http-layer)
   - 4.5 [Security Layer](#45-security-layer)
   - 4.6 [Observability](#46-observability)
5. [Domain Modules](#5-domain-modules)
   - 5.1 [Module Internal Architecture](#51-module-internal-architecture)
   - 5.2 [Module Registration & Auto-Discovery](#52-module-registration--auto-discovery)
   - 5.3 [Auth Module (Reference Implementation)](#53-auth-module-reference-implementation)
6. [Dependency Flow & Inversion](#6-dependency-flow--inversion)
7. [API Response Contract](#7-api-response-contract)
8. [Authentication & Authorization](#8-authentication--authorization)
9. [Database & Migrations](#9-database--migrations)
10. [Deployment](#10-deployment)
11. [Design Decisions & Trade-offs](#11-design-decisions--trade-offs)

---

## 1. Overview

**Arxmod** (Arx + Mod) is a modular application kernel for building layered, pluggable FastAPI backends. It provides the shared infrastructure (HTTP, persistence, security, observability) and a convention-based module system that allows domain modules to be developed, tested, and deployed independently.

Currently powering the GWM Route Planner backend — but designed to be reusable across projects. Swap out `modules/` and you have a new application on the same solid foundation.

### Core Principles

| Principle | Implementation |
|-----------|---------------|
| **Modularity** | Each business domain is an isolated module under `modules/` |
| **Dependency Inversion** | Application layer depends on abstract ports, not concrete infrastructure |
| **Uniform API Contract** | Every endpoint returns the same JSON envelope structure |
| **Separation of Concerns** | HTTP ↔ Application Logic ↔ Data Access are strictly separated |
| **Convention over Configuration** | Modules are auto-discovered; following the folder convention is enough |

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                          Client (React SPA)                         │
└───────────────────────────────┬─────────────────────────────────────┘
                                │ HTTP/REST + JWT Bearer
                                ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     Arxmod (FastAPI Application)                    │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │                       Middleware Stack                         │  │
│  │  CORS → APIVersionMiddleware → RequestIdMiddleware             │  │
│  └───────────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────────┐  │
│  │                     Exception Handlers                        │  │
│  │  ValidationError · HTTPException · Unhandled                  │  │
│  └───────────────────────────────────────────────────────────────┘  │
│                                                                     │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐   (modules/) │
│  │  Module: Auth │  │ Module: ...  │  │ Module: ...  │  ← auto-    │
│  │  /api/v1/auth │  │ /api/v1/...  │  │ /api/v1/...  │    discovered│
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘              │
│         │                 │                 │                       │
│  ┌──────┴─────────────────┴─────────────────┴───────────────────┐  │
│  │                    KERNEL (Arx layer)                          │  │
│  │  ┌────────────┐ ┌────────────┐ ┌────────────┐ ┌───────────┐  │  │
│  │  │ Persistence│ │  Security  │ │    HTTP    │ │Observabil.│  │  │
│  │  │  Engine    │ │  JWT+RBAC  │ │  Response  │ │ structlog │  │  │
│  │  │  Session   │ │  Ports     │ │  Errors    │ │ OTel      │  │  │
│  │  └─────┬──────┘ └────────────┘ └────────────┘ └───────────┘  │  │
│  └────────┼──────────────────────────────────────────────────────┘  │
│           │                                                         │
└───────────┼─────────────────────────────────────────────────────────┘
            ▼
┌─────────────────────┐
│   MySQL 8 Database  │
└─────────────────────┘
```

---

## 3. Project Layout

```
backend/
├── api_server/              # ASGI entry point (uvicorn api_server:app)
│   └── __init__.py          #   calls kernel.app.create_app()
│
├── kernel/                  # Shared infrastructure — the application kernel
│   ├── app.py               #   FastAPI factory, lifespan, middleware wiring
│   ├── config.py            #   Pydantic Settings (env vars / .env)
│   ├── db/
│   │   └── base.py          #   SQLAlchemy DeclarativeBase (single metadata)
│   ├── persistence/
│   │   ├── engine.py        #   Async & sync engine factories
│   │   └── session.py       #   Session factory creation & caching
│   ├── http/
│   │   ├── response.py      #   ApiResponse model + api_ok() helper
│   │   ├── error_handlers.py#   Centralized exception → JSON mapping
│   │   ├── middleware.py     #   RequestIdMiddleware, APIVersionMiddleware
│   │   ├── deps.py          #   get_db() — per-request AsyncSession
│   │   └── router_registry.py# Auto-discovery of module routers + hooks
│   ├── security/
│   │   ├── ports.py         #   AuthUserLookup protocol + AuthenticatedUser
│   │   ├── deps.py          #   require_principal(), require_permission()
│   │   ├── jwt_service.py   #   JWT encode/decode (access & refresh tokens)
│   │   ├── passwords.py     #   PBKDF2-HMAC-SHA256 hash & verify
│   │   └── principal.py     #   Principal dataclass (identity + roles)
│   └── observability.py     #   structlog config + OpenTelemetry setup
│
├── modules/                 # Domain modules (bounded contexts)
│   ├── __init__.py
│   └── auth/                #   Reference module (full layered structure)
│       ├── __init__.py      #     register(app) hook
│       ├── schemas.py       #     Pydantic request/response schemas
│       ├── http/
│       │   ├── routes.py    #       API route definitions
│       │   ├── deps.py      #       Dependency providers (controller factory)
│       │   └── controllers/
│       │       └── auth_controller.py
│       ├── application/
│       │   ├── ports.py     #       Abstract repository interface (ABC)
│       │   └── service.py   #       Business logic / use cases
│       └── infrastructure/
│           ├── models.py    #       SQLAlchemy ORM models
│           ├── repository.py#       Concrete repository implementation
│           └── auth_user_lookup.py  # Adapter for kernel security port
│
├── alembic/                 # Database migrations
├── scripts/                 # ETL & admin CLI tools
├── tests/                   # Pytest test suite
└── pyproject.toml           # Python project & dependency definition
```

---

## 4. Kernel

The **kernel** (`kernel/`) is the application's shared infrastructure layer. It provides services that all domain modules depend on but contains **zero business logic**. The kernel never imports from `modules/` — the dependency arrow always points inward.

### 4.1 Application Bootstrap

**File:** `kernel/app.py`

The `create_app()` factory follows a deterministic startup sequence:

```
1. Load Settings          (kernel/config.py)
2. Configure structlog    (kernel/observability.py)
3. Create FastAPI instance
4. Register exception handlers
5. Add middleware stack    (RequestId → APIVersion → CORS)
6. Auto-discover & mount module routers
7. Register lifespan:
   a. Create async DB engine + session factory
   b. Run module hooks     (register(app) on each module)
   c. Setup OpenTelemetry
```

**Lifespan** manages the database engine lifecycle — creating it on startup and disposing on shutdown. Module hooks run after the session factory is available, allowing modules to register services on `app.state`.

### 4.2 Configuration

**File:** `kernel/config.py`

Uses `pydantic-settings` for type-safe configuration from environment variables or `.env`:

| Setting | Default | Description |
|---------|---------|-------------|
| `database_url` | `mysql+asyncmy://...` | Async SQLAlchemy connection string |
| `api_version_header` | `v1` | Value for `X-API-Version` response header |
| `log_level` | `INFO` | structlog log level |
| `jwt_secret_key` | `change-me-in-production` | HMAC signing key for JWT tokens |
| `jwt_algorithm` | `HS256` | JWT signing algorithm |
| `access_token_ttl_minutes` | `15` | Access token expiration |
| `refresh_token_ttl_days` | `14` | Refresh token expiration |
| `password_hash_iterations` | `390000` | PBKDF2 iteration count |

Configuration is cached via `@lru_cache` — loaded once per process.

### 4.3 Persistence Layer

**Files:** `kernel/persistence/engine.py`, `kernel/persistence/session.py`, `kernel/db/base.py`

| Component | Purpose |
|-----------|---------|
| `Base` | Single `DeclarativeBase` — all ORM models inherit from this. Alembic uses `Base.metadata` for autogeneration. |
| `create_engine_from_settings()` | Creates `AsyncEngine` (asyncmy driver for MySQL) |
| `create_sync_engine_from_settings()` | Creates sync `Engine` (pymysql driver) for migrations & scripts |
| `get_session_factory()` | Returns `async_sessionmaker` bound to the engine |

**Per-request session** is provided via `kernel/http/deps.py`:

```python
async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    factory = request.app.state.session_factory
    async with factory() as session:
        yield session
```

Modules inject this via `Depends(get_db)` — they never create sessions directly.

### 4.4 HTTP Layer

#### Response Contract (`kernel/http/response.py`)

Every API response — success or error — conforms to:

```json
{
  "status": true,
  "message": "ok",
  "data": { ... },
  "code": 200
}
```

The `ApiResponse` Pydantic model enforces this shape. The `api_ok()` helper generates success payloads:

```python
def api_ok(data: Any = None, *, message: str = "ok", code: int = 200) -> dict:
```

#### Error Handlers (`kernel/http/error_handlers.py`)

Three global exception handlers ensure **every error** returns the same envelope:

| Exception | HTTP Status | Behavior |
|-----------|-------------|----------|
| `RequestValidationError` | 422 | Returns validation error details in `data` |
| `HTTPException` | varies | Maps FastAPI/Starlette HTTP errors |
| `Exception` (catch-all) | 500 | Logs full traceback, returns sanitized message |

#### Middleware (`kernel/http/middleware.py`)

| Middleware | Order | Function |
|------------|-------|----------|
| `CORSMiddleware` | outermost | Handles preflight; fully permissive in dev |
| `APIVersionMiddleware` | 2nd | Adds `X-API-Version` header to all responses |
| `RequestIdMiddleware` | innermost | Generates/propagates `X-Request-Id`; binds to structlog context |

#### Router Registry (`kernel/http/router_registry.py`)

Auto-discovers modules at startup:

```
modules/
├── auth/
│   └── http/
│       └── routes.py    → router   ← preferred (layered structure)
├── other_module/
│   └── router.py        → router   ← legacy (flat structure)
```

Resolution order: `http/routes.py` first, then `router.py` fallback. All discovered routers are mounted under `/api/v1`.

**Module Hooks:** `run_module_hooks(app)` calls `register(app)` on each module package that exposes it. This allows modules to register services on `app.state` during startup (e.g., auth registers `AuthUserLookup`).

### 4.5 Security Layer

**Directory:** `kernel/security/`

The security layer provides authentication and authorization primitives without depending on any module's implementation.

#### Ports (Contracts)

**File:** `kernel/security/ports.py`

```python
class AuthUserLookup(Protocol):
    async def get_user_by_id(self, user_id: int) -> AuthenticatedUser | None: ...
    async def list_user_role_names(self, user_id: int) -> list[str]: ...
    async def list_user_permission_codes(self, user_id: int) -> list[str]: ...
```

The auth module provides a concrete adapter (`SqlAlchemyAuthUserLookup`) and registers it on `app.state.auth_user_lookup` via the module hook. The kernel consumes this adapter through the protocol — **no direct import from modules**.

#### JWT Service (`kernel/security/jwt_service.py`)

| Function | Purpose |
|----------|---------|
| `create_access_token(sub, extra_claims)` | Issues short-lived access JWT |
| `create_refresh_token(sub)` | Issues long-lived refresh JWT with unique `jti` |
| `decode_token_or_401(token, expected_type)` | Validates & decodes; raises HTTP 401 on failure |

Tokens carry a `type` claim (`"access"` or `"refresh"`) to prevent misuse.

#### Password Hashing (`kernel/security/passwords.py`)

Uses **PBKDF2-HMAC-SHA256** with:
- Configurable iteration count (default: 390,000)
- Random 16-byte salt per password
- Constant-time comparison via `hmac.compare_digest`

#### Dependencies (`kernel/security/deps.py`)

| Dependency | Usage | Effect |
|------------|-------|--------|
| `require_principal` | `Depends(require_principal)` | Extracts & validates JWT → returns `Principal` |
| `require_permission(code)` | `Depends(require_permission("perm.code"))` | Like above + checks permission → returns `Principal` |

`Principal` dataclass carries: `user_id`, `email`, `roles: list[str]`, `permissions: list[str]`.

The `has_permission()` method supports a super-permission: `"auth.admin"` bypasses all checks.

### 4.6 Observability

**File:** `kernel/observability.py`

| Feature | Technology | Description |
|---------|-----------|-------------|
| **Structured logging** | structlog | JSON output; context vars for `request_id` correlation |
| **Distributed tracing** | OpenTelemetry | Optional OTLP exporter; auto-instruments FastAPI + SQLAlchemy |

Tracing is enabled only when `OTEL_EXPORTER_OTLP_ENDPOINT` env var is set.

---

## 5. Domain Modules

### 5.1 Module Internal Architecture

Every module follows a **three-layer architecture** inspired by Clean Architecture / Hexagonal (Ports & Adapters):

```
modules/<name>/
├── __init__.py              # Optional: register(app) hook
├── schemas.py               # Pydantic models for request/response validation
├── http/                    # ── Presentation Layer ──
│   ├── routes.py            #   FastAPI route definitions (thin)
│   ├── deps.py              #   Dependency providers (controller factories)
│   └── controllers/
│       └── <name>_controller.py  # Orchestrates use cases, maps to response
├── application/             # ── Application Layer ──
│   ├── ports.py             #   Abstract repository interfaces (ABC)
│   └── service.py           #   Business logic / use cases / commands / queries
└── infrastructure/          # ── Infrastructure Layer ──
    ├── models.py            #   SQLAlchemy ORM model definitions
    └── repository.py        #   Concrete repository implementation
```

#### Layer Responsibilities

| Layer | Knows About | Responsibility |
|-------|------------|----------------|
| **HTTP** (routes, controllers) | Schemas, Application, FastAPI | Request parsing, response shaping, auth enforcement |
| **Application** (services, ports) | Domain logic, abstract ports | Business rules, orchestration, use case coordination |
| **Infrastructure** (repository, models) | SQLAlchemy, database schema | Data access, ORM mapping, query building |

#### Dependency Direction

```
HTTP layer  ──depends on──►  Application layer  ◄──implements──  Infrastructure layer
 (routes)                     (ports / services)                   (repositories)
```

The application layer defines **ports** (abstract interfaces). Infrastructure implements them. HTTP consumes the application layer. This means:

- ✅ Application layer is **testable in isolation** (mock the ports)
- ✅ Infrastructure can be **swapped** (e.g., in-memory repo for tests)
- ✅ HTTP layer stays **thin** — just wiring

### 5.2 Module Registration & Auto-Discovery

Modules participate in the application through two mechanisms:

#### Router Auto-Discovery (Automatic)

Place a `router` variable (type `APIRouter`) in either:
- `modules/<name>/http/routes.py` (preferred)
- `modules/<name>/router.py` (legacy)

The kernel discovers and mounts it under `/api/v1` at startup. No manual registration needed.

#### Startup Hooks (Optional)

Define `register(app: FastAPI)` in `modules/<name>/__init__.py`:

```python
def register(app: FastAPI) -> None:
    """Called by kernel during lifespan startup."""
    # Register services on app.state, initialize module resources, etc.
```

The kernel calls this after the session factory is available.

### 5.3 Auth Module (Reference Implementation)

The `auth` module is the **canonical example** of the full module pattern:

```
modules/auth/
├── __init__.py                  # register() → sets app.state.auth_user_lookup
├── schemas.py                   # LoginIn, CreateUserIn, GenericEnvelope, ...
├── http/
│   ├── routes.py                # 11 endpoints: login, refresh, logout, me, users, roles, permissions
│   ├── deps.py                  # get_auth_controller() factory
│   └── controllers/
│       └── auth_controller.py   # AuthController — maps requests to services
├── application/
│   ├── ports.py                 # AuthRepository ABC (18 abstract methods)
│   └── service.py               # login(), refresh(), logout(), create_user(), bootstrap_admin()
└── infrastructure/
    ├── models.py                # User, Role, Permission, UserRole, RolePermission, RefreshToken
    ├── repository.py            # SqlAlchemyAuthRepository
    └── auth_user_lookup.py      # SqlAlchemyAuthUserLookup (implements kernel port)
```

#### Request Flow Example: `POST /api/v1/auth/login`

```
1. Client sends { username, password }
2. routes.py        → validates LoginIn schema → injects AuthController via Depends
3. auth_controller  → calls login() service function
4. service.py       → calls repo.get_user_by_username()
                    → verifies password via kernel.security.passwords
                    → issues JWT tokens via kernel.security.jwt_service
                    → stores refresh token via repo.store_refresh_token()
5. auth_controller  → wraps result in GenericEnvelope via api_ok()
6. Response:        → { status: true, message: "Login successful", data: { access_token, refresh_token }, code: 200 }
```

---

## 6. Dependency Flow & Inversion

### Import Rules

| From → To | Allowed? | Mechanism |
|-----------|----------|-----------|
| `kernel/` → `kernel/` | ✅ Yes | Direct import |
| `modules/` → `kernel/` | ✅ Yes | Direct import |
| `modules/X` → `modules/X` | ✅ Yes | Internal module imports |
| `kernel/` → `modules/` | ❌ **Never** | Use protocols + `app.state` registration |
| `modules/X` → `modules/Y` | ⚠️ Avoid | If needed, use kernel-level protocols |

### How Kernel Consumes Module Services

```
┌─────────────┐          ┌──────────────────┐
│   kernel/    │          │   modules/auth/  │
│  security/   │          │                  │
│   ports.py   │◄─ protocol ─┤  infrastructure/ │
│ (AuthUser    │          │  auth_user_      │
│   Lookup)    │          │  lookup.py       │
│              │          │                  │
│   deps.py    │── reads ─►│  __init__.py     │
│ (app.state.  │  app.state│  register(app)   │
│  auth_user_  │◄─ sets ──┤  sets lookup     │
│  lookup)     │          │                  │
└─────────────┘          └──────────────────┘
```

1. **Kernel defines a Protocol** (`AuthUserLookup` in `kernel/security/ports.py`)
2. **Module implements it** (`SqlAlchemyAuthUserLookup` in `modules/auth/infrastructure/`)
3. **Module registers** the implementation on `app.state` via `register(app)` hook
4. **Kernel consumes** via `app.state` — no import from modules needed

This pattern can be reused for any cross-module dependency.

---

## 7. API Response Contract

### Success Response

```json
{
  "status": true,
  "message": "ok",
  "data": { ... },
  "code": 200
}
```

### Error Response

```json
{
  "status": false,
  "message": "User not found",
  "data": null,
  "code": 404
}
```

### Validation Error (422)

```json
{
  "status": false,
  "message": "Request validation failed",
  "data": [
    {
      "loc": ["body", "username"],
      "msg": "String should have at least 3 characters",
      "type": "string_too_short"
    }
  ],
  "code": 422
}
```

### Response Envelope Schema

Module-specific envelopes extend `ApiResponse` with typed `data`:

```python
class GenericEnvelope(ApiResponse):
    model_config = ConfigDict(extra="forbid")
```

---

## 8. Authentication & Authorization

### Token Flow

```
┌────────┐                              ┌─────────────┐
│ Client │                              │ Arxmod API   │
└───┬────┘                              └──────┬──────┘
    │  POST /auth/login {user, pass}           │
    │─────────────────────────────────────────►│
    │  { access_token, refresh_token }         │
    │◄─────────────────────────────────────────│
    │                                          │
    │  GET /api/v1/... (Bearer access_token)   │
    │─────────────────────────────────────────►│
    │  { data: ... }                           │
    │◄─────────────────────────────────────────│
    │                                          │
    │  POST /auth/refresh { refresh_token }    │  ← when access_token expires
    │─────────────────────────────────────────►│
    │  { new access_token, new refresh_token } │
    │◄─────────────────────────────────────────│
    │                                          │
    │  POST /auth/logout { refresh_token }     │
    │─────────────────────────────────────────►│
    │  { ok }                                  │
    │◄─────────────────────────────────────────│
```

### RBAC Model

```
User ──M:N──► Role ──M:N──► Permission
```

| Table | Purpose |
|-------|---------|
| `auth_users` | User accounts (email, password hash, active flag) |
| `auth_roles` | Named roles (e.g., `admin`, `operator`, `viewer`) |
| `auth_permissions` | Permission codes (e.g., `auth.manage_users`, `routes.view`) |
| `auth_user_roles` | User ↔ Role assignment |
| `auth_role_permissions` | Role ↔ Permission grant |
| `auth_refresh_tokens` | Issued refresh tokens with JTI and revocation tracking |

### Protecting Endpoints

```python
# Require any authenticated user:
@router.get("/me")
async def me(principal: Principal = Depends(require_principal)):
    ...

# Require specific permission:
@router.get("/users")
async def list_users(_: Principal = Depends(require_permission("auth.manage_users"))):
    ...
```

---

## 9. Database & Migrations

### ORM Base

All models inherit from `kernel.db.base.Base` — a single `DeclarativeBase` instance providing unified metadata for Alembic.

### Alembic Configuration

- **Config:** `alembic.ini` + `alembic/env.py`
- **Driver:** Uses sync `pymysql` driver (Alembic doesn't support async)
- **Model discovery:** Models are imported in `alembic/env.py` to populate `Base.metadata`
- **Migration files:** `alembic/versions/` — sequential numbered files

### Adding a New Table

1. Define the model in `modules/<name>/infrastructure/models.py` inheriting from `Base`
2. Import it in `alembic/env.py`
3. Run: `alembic revision --autogenerate -m "description"`
4. Review and apply: `alembic upgrade head`

---

## 10. Deployment

### Docker

Arxmod ships as a single Docker image (see `docker-compose.yml`):

```dockerfile
FROM python:3.11-slim-bookworm
WORKDIR /app
COPY pyproject.toml README.md ./
COPY kernel ./kernel
COPY modules ./modules
COPY scripts ./scripts
COPY api_server ./api_server
COPY alembic.ini ./
COPY alembic ./alembic
RUN pip install --no-cache-dir -e .
ENTRYPOINT ["sh", "-c", "alembic upgrade head && exec uvicorn api_server:app --host 0.0.0.0 --port 8000"]
```

The entrypoint runs migrations before starting uvicorn — ensuring the schema is always up-to-date.

### Environment Variables

All configuration is driven by environment variables (or `.env` file). See [Configuration](#42-configuration) for the full list.

---

## 11. Design Decisions & Trade-offs

| Decision | Rationale |
|----------|-----------|
| **Modular monolith** over microservices | Single deployable; simpler ops for current team size; modules can be extracted later. Arxmod's kernel is reusable across projects. |
| **FastAPI** over Django/Flask | Native async, auto OpenAPI docs, type-safe dependency injection |
| **Ports & Adapters** in modules | Testability; infrastructure swappable; clean separation |
| **Protocol-based kernel ↔ module bridge** | Kernel stays independent; no circular imports; modules are truly pluggable |
| **Module hook system** (`register(app)`) | Modules can self-initialize without kernel knowing their internals |
| **PBKDF2 over bcrypt** | stdlib-only; no native extension dependencies; iteration count is tunable |
| **JWT with refresh rotation** | Stateless access verification; refresh tokens enable revocation |
| **CORS fully permissive (dev)** | Must be restricted before production deployment |
| **Single DeclarativeBase** | Alembic needs unified metadata; trade-off is shared import in `env.py` |
