# Architecture and dependency rules

[Core lifecycle and migration ownership](CORE.md) · In generated products kernel paths refer to the installed wheel. Use `arx migrate` for both SQL histories.

This guide describes default behavior. See [optional features](EXTENSIONS.md) for changes to authentication, storage access and background processing.

[فارسی](fa/ARCHITECTURE.md) · [Home](../README.md)

## Runtime topology

ArxMod 0.5.0 is a modular monolith with application ports and infrastructure adapters. It is designed to add product features without modifying kernel discovery. The CLI is development tooling.

```mermaid
flowchart TD
    ASGI["api_server:app"] --> Factory["create_app"]
    Factory --> Registry["Module registry"]
    Factory --> Lifecycle["Lifespan"]
    Registry --> Routes["Module routers"]
    Lifecycle --> Backend["Persistence factory"]
    Backend --> SQL["PostgreSQL / MySQL"]
    Backend --> Mongo["MongoDB"]
    Backend --> Redis["Redis"]
```

The app factory reads Settings, configures structlog, resolves module dependencies, registers error handlers and middleware, registers routes and optionally instruments FastAPI with OpenTelemetry. Lifespan creates a backend, stores it on app.state.backend, wraps it with PortableStore on app.state.store, initializes app.state.authenticate to None and enters module lifespans in dependency order. AsyncExitStack closes them in reverse order and closes the backend even when a later hook fails. Startup does not implicitly apply migrations or guarantee that the database is reachable.

## Request path

```mermaid
flowchart TD
    Request --> Middleware
    Middleware --> Router
    Router --> Auth["Principal dependency"]
    Router --> Controller
    Controller --> Service
    Service --> Port["Repository Protocol"]
    Adapter["Infrastructure Adapter"] -.-> Port
    Adapter --> Storage["Selected backend"]
    Controller --> Response["ApiResponse[T]"]
```

A generated HTTP dependency constructs Adapter -> Service -> Controller, using the backend or portable store from request.app.state. The application service only knows the Repository Protocol and Record. Controllers translate missing records and invalid data into HTTP errors. The model is Pydantic-based even for domain templates. For richer domain behavior add explicit entities, policies and use cases as required.

## Module manifest and lifecycle

A directory whose name is a Python identifier, excluding names starting with underscore or dot, is discovered from the modules package directory. The CLI uses stricter snake_case rules. Each active directory must have module.py exporting an instance of Module with a matching name.

| Manifest field | Default | Meaning |
| --- | --- | --- |
| name | required | Module identifier |
| router | None | Flat APIRouter, included under /api/v1 |
| dependencies | () | Other module names; startup before consumer |
| lifespan | None | Callable receiving FastAPI and returning an async context manager |
| load_models | None | Synchronous model-import callback for Alembic |
| public | False | Whether entire router bypasses default principal dependency |

Dependencies are topologically ordered, with sorted traversal for deterministic independent modules. Missing or cyclic dependencies and duplicate names fail. Unknown ENABLED_MODULES entries fail. Route registration rejects non-APIRoute routes and duplicate method/path patterns after replacing parameter placeholders with {}. This is a limited collision check; ambiguous static/dynamic route ordering still requires review.

## Dependency direction

| Layer | Responsibility | Allowed dependency guidance |
| --- | --- | --- |
| domain | business invariants and domain errors | standard library, domain types |
| application | use cases, DTOs and ports | own domain, stable contracts and public interfaces |
| infrastructure | database and external-service adapters | application ports, native libraries |
| http | validation, injection, controllers and routes | application contracts, adapter wiring |
| module.py | composition and lifecycle | all own layers as needed |
| public.py | cross-module API | stable DTOs and service contracts |

Other modules should import only modules.NAME.public and declare NAME in dependencies. Avoid imports of another module's models or repositories. Keep SQLAlchemy, FastAPI and driver imports out of domain/application. Repository Protocol return types must not leak persistence models in custom code. Use a single transaction boundary in a use case requiring atomic writes.

The static validator and architecture tests enforce subsets of these rules. See [CLI](CLI.md) for what is actually checked. The runtime can accept manual manifests outside the literal syntax expected by the CLI. Keep manifests literal to use the development tools consistently.

## HTTP conventions

Response envelope: status (bool), message (str), data (typed or null), code (int, default 200). Set the HTTP status separately on the route or Response. Validation errors include field locations and error types; HTTP exceptions preserve headers; generic errors hide exception details. X-Request-Id accepts 1–100 characters matching [a-zA-Z0-9._:-], otherwise a UUID is generated. X-API-Version is v1. The error handler logs the request ID and exception class. OpenAPI describes typed success responses; custom error envelopes need explicit per-route response documentation when client generation requires them.

## Source map

- kernel/app.py: assembly, lifespan, HTTP routes.
- kernel/modules/registry.py: manifest, discovery and ordering.
- kernel/persistence/ports.py and factory.py: Store, Backend and selection.
- kernel/http/: dependencies, middleware, responses and error handling.
- kernel/security/__init__.py: identity extension contract.
