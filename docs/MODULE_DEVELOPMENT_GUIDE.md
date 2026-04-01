# Arxmod — Module Development Guide

> **Audience:** Backend developers building new domain modules on Arxmod  
> **Prerequisite:** Read [ARCHITECTURE.md](./ARCHITECTURE.md) first  
> **Reference implementation:** `modules/auth/`

---

## Table of Contents

1. [Quick Start — Create a Module in 5 Minutes](#1-quick-start--create-a-module-in-5-minutes)
2. [Module Structure Reference](#2-module-structure-reference)
3. [Layer-by-Layer Guide](#3-layer-by-layer-guide)
   - 3.1 [Infrastructure Layer](#31-infrastructure-layer-models--repository)
   - 3.2 [Application Layer](#32-application-layer-ports--services)
   - 3.3 [HTTP Layer](#33-http-layer-routes--controllers--deps)
   - 3.4 [Schemas](#34-schemas)
4. [Database Migrations](#4-database-migrations)
5. [Dependency Injection](#5-dependency-injection)
6. [Authentication & Authorization](#6-authentication--authorization)
7. [Module Hooks](#7-module-hooks-registerapp)
8. [Testing](#8-testing)
9. [Conventions & Rules](#9-conventions--rules)
10. [Complete Example: Building the `customers` Module](#10-complete-example-building-the-customers-module)
11. [Checklist](#11-checklist)

---

## 1. Quick Start — Create a Module in 5 Minutes

```bash
# 1. Create the directory structure
mkdir -p modules/customers/{http/controllers,application,infrastructure}

# 2. Create __init__.py files
touch modules/customers/__init__.py
touch modules/customers/http/__init__.py
touch modules/customers/http/controllers/__init__.py
touch modules/customers/application/__init__.py
touch modules/customers/infrastructure/__init__.py
```

Then create these files (detailed in sections below):

| # | File | Purpose |
|---|------|---------|
| 1 | `infrastructure/models.py` | ORM model |
| 2 | `infrastructure/repository.py` | Data access |
| 3 | `application/ports.py` | Abstract interface |
| 4 | `application/service.py` | Business logic |
| 5 | `schemas.py` | Request/response schemas |
| 6 | `http/controllers/<name>_controller.py` | Controller |
| 7 | `http/deps.py` | Dependency factories |
| 8 | `http/routes.py` | Route definitions |

Register the model in `alembic/env.py`, run migration, and you're done.

---

## 2. Module Structure Reference

```
modules/<name>/
├── __init__.py                    # Module root (optional register(app) hook)
├── schemas.py                     # Pydantic request/response models
│
├── http/                          # ── Presentation Layer ──
│   ├── __init__.py
│   ├── routes.py                  # APIRouter + route definitions
│   ├── deps.py                    # Dependency provider functions
│   └── controllers/
│       ├── __init__.py
│       └── <name>_controller.py   # Request → service orchestration
│
├── application/                   # ── Application Layer ──
│   ├── __init__.py
│   ├── ports.py                   # Abstract repository interface (ABC)
│   └── service.py                 # Business logic / use cases
│
└── infrastructure/                # ── Infrastructure Layer ──
    ├── __init__.py
    ├── models.py                  # SQLAlchemy ORM models
    └── repository.py              # Concrete repository implementation
```

### What Goes Where

| I want to... | Put it in... |
|---------------|-------------|
| Define a database table | `infrastructure/models.py` |
| Write a SQL query | `infrastructure/repository.py` |
| Define a repository interface | `application/ports.py` |
| Implement business rules | `application/service.py` |
| Validate request body | `schemas.py` |
| Define an API endpoint | `http/routes.py` |
| Orchestrate services for a request | `http/controllers/` |
| Wire up dependencies | `http/deps.py` |

---

## 3. Layer-by-Layer Guide

### 3.1 Infrastructure Layer (Models & Repository)

#### ORM Model

```python
# modules/customers/infrastructure/models.py

from __future__ import annotations

from sqlalchemy import Integer, String, Float
from sqlalchemy.orm import Mapped, mapped_column

from kernel.db.base import Base


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    lat: Mapped[float] = mapped_column(Float, default=0.0)
    lng: Mapped[float] = mapped_column(Float, default=0.0)
```

**Rules:**
- Always inherit from `kernel.db.base.Base`
- Use explicit `__tablename__`
- Use SQLAlchemy 2.0 `Mapped[]` type annotations
- Prefix table names to avoid collisions if needed (e.g., `auth_users`)

#### Repository

```python
# modules/customers/infrastructure/repository.py

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.customers.application.ports import CustomerReadRepository
from modules.customers.infrastructure.models import Customer


class SqlAlchemyCustomerRepository(CustomerReadRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[dict[str, Any]]:
        stmt = select(Customer).order_by(Customer.id)
        rows = (await self._session.scalars(stmt)).all()
        return [self._to_dict(r) for r in rows]

    async def get_by_id(self, customer_id: int) -> dict[str, Any] | None:
        row = await self._session.get(Customer, customer_id)
        return self._to_dict(row) if row else None

    @staticmethod
    def _to_dict(row: Customer) -> dict[str, Any]:
        return {
            "id": row.id,
            "name": row.name,
            "email": row.email,
            "lat": row.lat,
            "lng": row.lng,
        }
```

**Rules:**
- Repository receives `AsyncSession` in `__init__`
- Implements the abstract port from `application/ports.py`
- Handles all SQLAlchemy query logic
- Returns plain dicts or domain objects — never leaks ORM models to upper layers

### 3.2 Application Layer (Ports & Services)

#### Ports (Abstract Interface)

```python
# modules/customers/application/ports.py

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class CustomerReadRepository(ABC):
    @abstractmethod
    async def list_all(self) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def get_by_id(self, customer_id: int) -> dict[str, Any] | None:
        ...
```

**Rules:**
- Use `ABC` + `@abstractmethod`
- Type hints use plain Python types (dicts, dataclasses), **not** ORM models
- One port per bounded responsibility (e.g., `ReadRepository`, `WriteRepository`)

#### Service (Business Logic)

```python
# modules/customers/application/service.py

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status

from kernel.http.response import api_ok
from modules.customers.application.ports import CustomerReadRepository


async def list_customers(repo: CustomerReadRepository) -> dict[str, Any]:
    """Use case: list all customers."""
    rows = await repo.list_all()
    return api_ok(rows)


async def get_customer(repo: CustomerReadRepository, customer_id: int) -> dict[str, Any]:
    """Use case: get single customer by ID."""
    row = await repo.get_by_id(customer_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return api_ok(row)
```

**Rules:**
- Functions receive the **abstract port** as parameter, not the concrete repository
- Each function = one **use case**
- Wrap successful results with `api_ok()` from `kernel.http.response`
- Raise `HTTPException` for business rule violations
- **No SQLAlchemy imports** — this layer is database-agnostic

### 3.3 HTTP Layer (Routes & Controllers & Deps)

#### Controller

```python
# modules/customers/http/controllers/customer_controller.py

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from modules.customers.application.service import list_customers, get_customer
from modules.customers.infrastructure.repository import SqlAlchemyCustomerRepository
from modules.customers.schemas import CustomerEnvelope


class CustomerController:
    """Maps HTTP requests to application use cases."""

    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._repo = SqlAlchemyCustomerRepository(db)

    async def list_customers(self) -> CustomerEnvelope:
        payload = await list_customers(self._repo)
        return CustomerEnvelope(**payload)

    async def get_customer(self, customer_id: int) -> CustomerEnvelope:
        payload = await get_customer(self._repo, customer_id)
        return CustomerEnvelope(**payload)
```

**Rules:**
- Controller receives `AsyncSession` and creates the **concrete** repository
- Controller is the **composition root** — it wires abstract ports to implementations
- Each method returns a **typed envelope** (Pydantic model)
- Keep controllers thin — delegate logic to `application/service.py`

#### Dependency Providers

```python
# modules/customers/http/deps.py

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.http.deps import get_db
from modules.customers.http.controllers.customer_controller import CustomerController


def get_customer_controller(db: AsyncSession = Depends(get_db)) -> CustomerController:
    return CustomerController(db)
```

**Rules:**
- Always use `Depends(get_db)` for the session — never create sessions manually
- One factory function per controller
- This is the only place where FastAPI's DI system connects to the module

#### Routes

```python
# modules/customers/http/routes.py

from __future__ import annotations

from fastapi import APIRouter, Depends

from kernel.security.deps import require_principal
from kernel.security.principal import Principal
from modules.customers.http.controllers.customer_controller import CustomerController
from modules.customers.http.deps import get_customer_controller
from modules.customers.schemas import CustomerEnvelope

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=CustomerEnvelope)
async def list_customers_route(
    ctrl: CustomerController = Depends(get_customer_controller),
) -> CustomerEnvelope:
    return await ctrl.list_customers()


@router.get("/{customer_id}", response_model=CustomerEnvelope)
async def get_customer_route(
    customer_id: int,
    ctrl: CustomerController = Depends(get_customer_controller),
    _: Principal = Depends(require_principal),  # require authentication
) -> CustomerEnvelope:
    return await ctrl.get_customer(customer_id)
```

**Rules:**
- Variable **must** be named `router` (type `APIRouter`) — this is how auto-discovery finds it
- File **must** be at `modules/<name>/http/routes.py`
- Set `prefix` and `tags` on the router
- Route functions should be **one-liners** — just call the controller
- Use `response_model` for OpenAPI documentation

### 3.4 Schemas

```python
# modules/customers/schemas.py

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from kernel.http.response import ApiResponse


# ── Response Envelopes ──

class CustomerEnvelope(ApiResponse):
    """Standard envelope for customer API responses."""
    model_config = ConfigDict(extra="forbid")


# ── Request Bodies ──

class CreateCustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=255)
    lat: float = Field(default=0.0, ge=-90, le=90)
    lng: float = Field(default=0.0, ge=-180, le=180)


class UpdateCustomerIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
```

**Rules:**
- Response envelopes extend `ApiResponse` (provides `status`, `message`, `data`, `code`)
- Request bodies are plain `BaseModel` with `Field` validators
- Use `ConfigDict(extra="forbid")` on envelopes to catch typos
- Naming convention: `<Entity>Envelope` for responses, `<Action><Entity>In` for requests

---

## 4. Database Migrations

After creating your ORM model:

### Step 1: Register the model in Alembic

```python
# alembic/env.py — add this import alongside existing ones:
from modules.customers.infrastructure.models import Customer  # noqa: F401
```

This import ensures `Base.metadata` includes your table when Alembic runs autogeneration.

### Step 2: Generate migration

```bash
docker exec arxmod alembic revision --autogenerate -m "add customers table"
```

### Step 3: Review the generated file

Check `alembic/versions/<revision>_add_customers_table.py` — verify columns, indexes, constraints.

### Step 4: Apply

```bash
docker exec arxmod alembic upgrade head
```

> **Note:** The Docker entrypoint runs `alembic upgrade head` on every container start, so deployed environments apply migrations automatically.

---

## 5. Dependency Injection

The project uses **FastAPI's `Depends()`** for all dependency injection. Here's the injection chain:

```
Route function
  └── Depends(get_customer_controller)
        └── Depends(get_db)              ← kernel provides AsyncSession
              └── app.state.session_factory
```

### Common Dependencies from Kernel

| Dependency | Import | Provides |
|------------|--------|----------|
| `get_db` | `kernel.http.deps` | `AsyncSession` (per-request, auto-closed) |
| `require_principal` | `kernel.security.deps` | `Principal` (authenticated user) |
| `require_permission(code)` | `kernel.security.deps` | `Principal` (with permission check) |

### Custom Dependencies

Create module-specific deps in `http/deps.py`:

```python
from fastapi import Depends
from kernel.http.deps import get_db
from kernel.security.deps import require_principal, require_permission

# Controller with DB only (public endpoint)
def get_customer_controller(db = Depends(get_db)):
    return CustomerController(db)

# Controller with DB + authenticated user
def get_customer_controller_auth(
    db = Depends(get_db),
    principal = Depends(require_principal),
):
    return CustomerController(db, principal)
```

---

## 6. Authentication & Authorization

### Public Endpoints (No Auth)

Simply don't add any auth dependency:

```python
@router.post("/login", response_model=GenericEnvelope)
async def login(payload: LoginIn, ctrl = Depends(get_auth_controller)):
    return await ctrl.login(payload)
```

### Authenticated Endpoints (Any Valid User)

```python
@router.get("/me", response_model=GenericEnvelope)
async def me(
    principal: Principal = Depends(require_principal),
    ctrl = Depends(get_controller),
):
    return await ctrl.me(principal)
```

### Permission-Protected Endpoints

```python
@router.get("/users", response_model=GenericEnvelope)
async def list_users(
    _: Principal = Depends(require_permission("auth.manage_users")),
    ctrl = Depends(get_controller),
):
    return await ctrl.list_users()
```

### Permission Code Convention

Use dot-notation: `<module>.<action>`:

```
auth.manage_users
auth.manage_roles
customers.view
customers.edit
routes.plan
routes.approve
visits.record
```

### Super Permission

`auth.admin` bypasses all permission checks. The `Principal.has_permission()` method checks for this automatically.

---

## 7. Module Hooks (`register(app)`)

If your module needs to register services or perform initialization at startup, define a `register` function in the module's `__init__.py`:

```python
# modules/customers/__init__.py

from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fastapi import FastAPI


def register(app: FastAPI) -> None:
    """Called by kernel during application lifespan startup."""
    # Example: register a shared service on app.state
    from modules.customers.infrastructure.some_service import CustomerCacheService
    app.state.customer_cache = CustomerCacheService(app.state.session_factory)
```

**When to use:**
- Your module provides a service that the kernel or other modules consume via `app.state`
- You need to initialize background tasks or caches at startup
- You need to validate configuration at startup

**When NOT to use:**
- Router registration (handled automatically)
- Simple CRUD modules (no hook needed)

---

## 8. Testing

### Test File Location

```
tests/
├── conftest.py              # Shared fixtures (mysql_available, etc.)
├── test_health.py           # Kernel tests
├── test_http_infra.py       # Error handler / middleware tests
└── test_customers_api.py    # Module-specific tests
```

### Integration Test Example

```python
# tests/test_customers_api.py

from __future__ import annotations

from fastapi.testclient import TestClient

from api_server import app


def test_list_customers(mysql_available) -> None:
    with TestClient(app) as client:
        r = client.get("/api/v1/customers")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] is True
    assert isinstance(body["data"], list)
    assert body["code"] == 200


def test_get_customer_not_found(mysql_available) -> None:
    with TestClient(app) as client:
        r = client.get("/api/v1/customers/999999")
    assert r.status_code == 404
    body = r.json()
    assert body["status"] is False
```

### Unit Test Example (Mocked Repository)

```python
# tests/test_customer_service.py

from __future__ import annotations

import pytest

from modules.customers.application.service import list_customers


class FakeCustomerRepo:
    async def list_all(self):
        return [{"id": 1, "name": "Test"}]

    async def get_by_id(self, customer_id):
        return None


@pytest.mark.asyncio
async def test_list_customers_returns_envelope():
    repo = FakeCustomerRepo()
    result = await list_customers(repo)
    assert result["status"] is True
    assert len(result["data"]) == 1
```

This is possible **because** the service depends on the abstract port, not SQLAlchemy.

### Running Tests

```bash
# In Docker:
docker exec arxmod python -m pytest tests/ -v

# Locally (with venv):
pytest tests/ -v
```

---

## 9. Conventions & Rules

### Naming Conventions

| Item | Convention | Example |
|------|-----------|---------|
| Module directory | `snake_case` | `modules/operational_tasks/` |
| Table name | `snake_case`, plural | `customers`, `auth_users` |
| Router prefix | `kebab-case` | `/operational-tasks` |
| Router tag | `kebab-case` | `operational-tasks` |
| Route function | `<action>_<entity>_route` | `list_customers_route` |
| Controller class | `<Entity>Controller` | `CustomerController` |
| Repository class | `SqlAlchemy<Entity>Repository` | `SqlAlchemyCustomerRepository` |
| Port class | `<Entity><Type>Repository` | `CustomerReadRepository` |
| Schema (request) | `<Action><Entity>In` | `CreateCustomerIn` |
| Schema (envelope) | `<Entity>Envelope` | `CustomerEnvelope` |
| Service function | `<verb>_<entity>` | `list_customers`, `create_customer` |
| Permission code | `<module>.<action>` | `customers.view` |

### Import Rules

```
✅ modules/customers/ → kernel/           (always OK)
✅ modules/customers/ → modules/customers/ (internal OK)
❌ kernel/            → modules/           (NEVER direct import)
⚠️ modules/customers/ → modules/visits/    (avoid; use kernel ports if needed)
```

### Code Style

- Use `from __future__ import annotations` at the top of every file
- Type-annotate all function signatures
- Use `async def` for all database-touching functions
- Use `Mapped[]` type annotations for ORM columns (SQLAlchemy 2.0 style)
- Route functions should be thin — one line calling the controller
- Controllers should be thin — wire repo + call service
- Business logic lives in `application/service.py`

### File Requirements for Auto-Discovery

| Requirement | Details |
|-------------|---------|
| Router variable | Must be named `router` and be an `APIRouter` instance |
| Router location | `modules/<name>/http/routes.py` (preferred) or `modules/<name>/router.py` |
| Module hook | `register(app)` function in `modules/<name>/__init__.py` (optional) |

---

## 10. Complete Example: Building the `customers` Module

This is a step-by-step walkthrough building a complete module from scratch.

### Step 1: Create directory structure

```bash
mkdir -p modules/customers/{http/controllers,application,infrastructure}
touch modules/customers/__init__.py
touch modules/customers/http/__init__.py
touch modules/customers/http/controllers/__init__.py
touch modules/customers/application/__init__.py
touch modules/customers/infrastructure/__init__.py
```

### Step 2: Define the ORM model

```python
# modules/customers/infrastructure/models.py

from __future__ import annotations

import datetime as dt

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from kernel.db.base import Base


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    email: Mapped[str] = mapped_column(String(255), default="", index=True)
    phone: Mapped[str] = mapped_column(String(64), default="")
    address: Mapped[str] = mapped_column(String(512), default="")
    city: Mapped[str] = mapped_column(String(128), default="")
    lat: Mapped[float] = mapped_column(Float, default=0.0)
    lng: Mapped[float] = mapped_column(Float, default=0.0)
    active: Mapped[int] = mapped_column(Integer, default=1)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)
```

### Step 3: Define the abstract port

```python
# modules/customers/application/ports.py

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class CustomerReadRepository(ABC):
    @abstractmethod
    async def list_all(self) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def get_by_id(self, customer_id: int) -> dict[str, Any] | None:
        ...


class CustomerWriteRepository(ABC):
    @abstractmethod
    async def create(self, *, name: str, email: str, phone: str,
                     address: str, city: str, lat: float, lng: float) -> dict[str, Any]:
        ...

    @abstractmethod
    async def update(self, customer_id: int, **fields: Any) -> dict[str, Any] | None:
        ...

    @abstractmethod
    async def commit(self) -> None:
        ...
```

### Step 4: Implement the repository

```python
# modules/customers/infrastructure/repository.py

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.customers.application.ports import CustomerReadRepository, CustomerWriteRepository
from modules.customers.infrastructure.models import Customer


class SqlAlchemyCustomerRepository(CustomerReadRepository, CustomerWriteRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self) -> list[dict[str, Any]]:
        stmt = select(Customer).order_by(Customer.id)
        rows = (await self._session.scalars(stmt)).all()
        return [self._to_dict(r) for r in rows]

    async def get_by_id(self, customer_id: int) -> dict[str, Any] | None:
        row = await self._session.get(Customer, customer_id)
        return self._to_dict(row) if row else None

    async def create(self, *, name: str, email: str, phone: str,
                     address: str, city: str, lat: float, lng: float) -> dict[str, Any]:
        customer = Customer(
            name=name, email=email, phone=phone,
            address=address, city=city, lat=lat, lng=lng,
        )
        self._session.add(customer)
        await self._session.flush()  # get the auto-generated ID
        return self._to_dict(customer)

    async def update(self, customer_id: int, **fields: Any) -> dict[str, Any] | None:
        row = await self._session.get(Customer, customer_id)
        if row is None:
            return None
        for key, value in fields.items():
            if hasattr(row, key) and value is not None:
                setattr(row, key, value)
        await self._session.flush()
        return self._to_dict(row)

    async def commit(self) -> None:
        await self._session.commit()

    @staticmethod
    def _to_dict(row: Customer) -> dict[str, Any]:
        return {
            "id": row.id,
            "name": row.name,
            "email": row.email,
            "phone": row.phone,
            "address": row.address,
            "city": row.city,
            "lat": row.lat,
            "lng": row.lng,
            "active": bool(row.active),
            "notes": row.notes,
            "created_at": row.created_at.isoformat() if row.created_at else "",
            "updated_at": row.updated_at.isoformat() if row.updated_at else "",
        }
```

### Step 5: Write the service layer

```python
# modules/customers/application/service.py

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status

from kernel.http.response import api_ok
from modules.customers.application.ports import CustomerReadRepository, CustomerWriteRepository


async def list_customers(repo: CustomerReadRepository) -> dict[str, Any]:
    rows = await repo.list_all()
    return api_ok(rows)


async def get_customer(repo: CustomerReadRepository, customer_id: int) -> dict[str, Any]:
    row = await repo.get_by_id(customer_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    return api_ok(row)


async def create_customer(
    repo: CustomerWriteRepository,
    *,
    name: str,
    email: str,
    phone: str = "",
    address: str = "",
    city: str = "",
    lat: float = 0.0,
    lng: float = 0.0,
) -> dict[str, Any]:
    result = await repo.create(
        name=name, email=email, phone=phone,
        address=address, city=city, lat=lat, lng=lng,
    )
    await repo.commit()
    return api_ok(result, message="Customer created")


async def update_customer(
    repo: CustomerWriteRepository,
    customer_id: int,
    **fields: Any,
) -> dict[str, Any]:
    # Remove None values
    updates = {k: v for k, v in fields.items() if v is not None}
    if not updates:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No fields to update")
    result = await repo.update(customer_id, **updates)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found")
    await repo.commit()
    return api_ok(result, message="Customer updated")
```

### Step 6: Create schemas

```python
# modules/customers/schemas.py

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from kernel.http.response import ApiResponse


class CustomerEnvelope(ApiResponse):
    model_config = ConfigDict(extra="forbid")


class CreateCustomerIn(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    email: str = Field(min_length=3, max_length=255)
    phone: str = Field(default="", max_length=64)
    address: str = Field(default="", max_length=512)
    city: str = Field(default="", max_length=128)
    lat: float = Field(default=0.0, ge=-90, le=90)
    lng: float = Field(default=0.0, ge=-180, le=180)


class UpdateCustomerIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    email: str | None = Field(default=None, min_length=3, max_length=255)
    phone: str | None = Field(default=None, max_length=64)
    address: str | None = Field(default=None, max_length=512)
    city: str | None = Field(default=None, max_length=128)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
```

### Step 7: Build the controller

```python
# modules/customers/http/controllers/customer_controller.py

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from modules.customers.application.service import (
    create_customer,
    get_customer,
    list_customers,
    update_customer,
)
from modules.customers.infrastructure.repository import SqlAlchemyCustomerRepository
from modules.customers.schemas import CreateCustomerIn, CustomerEnvelope, UpdateCustomerIn


class CustomerController:
    def __init__(self, db: AsyncSession) -> None:
        self._db = db
        self._repo = SqlAlchemyCustomerRepository(db)

    async def list_customers(self) -> CustomerEnvelope:
        payload = await list_customers(self._repo)
        return CustomerEnvelope(**payload)

    async def get_customer(self, customer_id: int) -> CustomerEnvelope:
        payload = await get_customer(self._repo, customer_id)
        return CustomerEnvelope(**payload)

    async def create_customer(self, data: CreateCustomerIn) -> CustomerEnvelope:
        payload = await create_customer(
            self._repo,
            name=data.name, email=data.email, phone=data.phone,
            address=data.address, city=data.city, lat=data.lat, lng=data.lng,
        )
        return CustomerEnvelope(**payload)

    async def update_customer(self, customer_id: int, data: UpdateCustomerIn) -> CustomerEnvelope:
        payload = await update_customer(
            self._repo, customer_id,
            name=data.name, email=data.email, phone=data.phone,
            address=data.address, city=data.city, lat=data.lat, lng=data.lng,
        )
        return CustomerEnvelope(**payload)
```

### Step 8: Wire dependencies

```python
# modules/customers/http/deps.py

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from kernel.http.deps import get_db
from modules.customers.http.controllers.customer_controller import CustomerController


def get_customer_controller(db: AsyncSession = Depends(get_db)) -> CustomerController:
    return CustomerController(db)
```

### Step 9: Define routes

```python
# modules/customers/http/routes.py

from __future__ import annotations

from fastapi import APIRouter, Depends

from kernel.security.deps import require_permission
from kernel.security.principal import Principal
from modules.customers.http.controllers.customer_controller import CustomerController
from modules.customers.http.deps import get_customer_controller
from modules.customers.schemas import CreateCustomerIn, CustomerEnvelope, UpdateCustomerIn

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=CustomerEnvelope)
async def list_customers_route(
    ctrl: CustomerController = Depends(get_customer_controller),
    _: Principal = Depends(require_permission("customers.view")),
) -> CustomerEnvelope:
    return await ctrl.list_customers()


@router.get("/{customer_id}", response_model=CustomerEnvelope)
async def get_customer_route(
    customer_id: int,
    ctrl: CustomerController = Depends(get_customer_controller),
    _: Principal = Depends(require_permission("customers.view")),
) -> CustomerEnvelope:
    return await ctrl.get_customer(customer_id)


@router.post("", response_model=CustomerEnvelope, status_code=201)
async def create_customer_route(
    payload: CreateCustomerIn,
    ctrl: CustomerController = Depends(get_customer_controller),
    _: Principal = Depends(require_permission("customers.edit")),
) -> CustomerEnvelope:
    return await ctrl.create_customer(payload)


@router.patch("/{customer_id}", response_model=CustomerEnvelope)
async def update_customer_route(
    customer_id: int,
    payload: UpdateCustomerIn,
    ctrl: CustomerController = Depends(get_customer_controller),
    _: Principal = Depends(require_permission("customers.edit")),
) -> CustomerEnvelope:
    return await ctrl.update_customer(customer_id, payload)
```

### Step 10: Register model in Alembic & migrate

```python
# In alembic/env.py, add:
from modules.customers.infrastructure.models import Customer  # noqa: F401
```

```bash
docker exec arxmod alembic revision --autogenerate -m "add customers table"
docker exec arxmod alembic upgrade head
```

**Done!** The module is now auto-discovered and serving at `/api/v1/customers`.

---

## 11. Checklist

Use this checklist when building a new module:

- [ ] **Directory structure** created with all `__init__.py` files
- [ ] **ORM model** inherits from `kernel.db.base.Base`
- [ ] **Abstract port** defines repository interface with `ABC`
- [ ] **Repository** implements the port using SQLAlchemy
- [ ] **Service** contains business logic, depends only on abstract port
- [ ] **Schemas** defined: request bodies + response envelope
- [ ] **Controller** wires repository to service, returns typed envelope
- [ ] **Dependencies** (`deps.py`) wires controller with `get_db`
- [ ] **Routes** defined in `http/routes.py` with `router` variable
- [ ] **Auth** applied: `require_principal` or `require_permission` where needed
- [ ] **Alembic** model imported in `env.py`
- [ ] **Migration** generated and reviewed
- [ ] **Tests** written (at minimum: integration test for each endpoint)
- [ ] **No import violations**: module doesn't import from kernel internals or other modules
