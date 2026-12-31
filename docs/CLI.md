# Arx CLI 0.6.1

[Core lifecycle and migration ownership](CORE.md) · In generated products kernel paths refer to the installed wheel. Use `arx migrate` for both SQL histories.

`arx core:version` · `arx core:check [--version X.Y.Z]` · `arx core:upgrade --version X.Y.Z [--dry-run]` · `arx core:rollback [--dry-run]`

[update:check · self-update [--version X.Y.Z] · uninstall [--yes]](START.md)

[Standalone installation, new, presets and project commands](START.md)

[فارسی](fa/CLI.md) · [Home](../README.md)

## Setup

```bash
uv sync --locked --extra dev
source .venv/bin/activate
arx --help
```

Equivalent invocation without activation: `uv run --locked arx --help`. The console script is declared in `pyproject.toml` as `arx_cli.main:main`. Run generators from the framework root or the product root with arx.toml. The CLI uses argparse and packaged text templates. Every subcommand accepts `-h` / `--help`.

## Complete command reference

| Command | Positional arguments | Options besides help | Result |
| --- | --- | --- | --- |
| `arx init ../product` | destination (required) | `--dry-run` | New source tree based on the current kernel |
| `arx make:module contacts` | module name (required) | See next table | New module and optional SQL revision |
| `arx make:controller contacts SearchController` | module, optional label | `--dry-run` | HTTP controller class with execute stub |
| `arx make:service contacts SearchService` | module, optional label | `--dry-run` | Application service class with execute stub |
| `arx make:repository contacts SearchRepository` | module, optional label | `--dry-run` | Protocol in application and Adapter stub in infrastructure |
| `arx make:model contacts ContactRow` | module, optional label | `--dry-run` | SQLAlchemy model with 96-character string ID |
| `arx make:usecase contacts CreateContact` | module, optional label | `--dry-run` | Application use case with execute stub |
| `arx make:migration contacts` | module (required) | `--dry-run` | New revision after current Alembic head |
| `arx make:event contacts ContactCreated` | module, optional label | `--dry-run` | Frozen dataclass with string ID in domain |
| `arx make:test contacts SearchContract` | module, optional label | `--dry-run` | Test that asserts manifest name |
| `arx module:list` | none | none | Sorted discovered names on stdout |
| `arx module:validate contacts` | optional module name | none | Static validation |
| `arx module:graph` | none | `--format mermaid\|json` (default mermaid) | Dependency graph |
| `arx doctor` | none | none | Static checks, active storage compatibility and OpenAPI construction |

Component generation requires an existing module manifest. Optional labels default to the module name converted to PascalCase followed by the command kind in title case (e.g. ContactsService). Explicit labels must match `[A-Z][A-Za-z0-9]{0,62}`; reserved labels True, None, False, Base, Protocol, Adapter, String and Mapped are rejected. File names use the generator's capital-to-underscore conversion (e.g. SearchService becomes search_service.py). Controller, service, usecase and repository stubs require implementation and wiring. Events are data classes only. Models are SQL-specific and must be imported by load_models. Manual migration skeletons raise NotImplementedError in both directions until completed. Extra components are not automatically registered as routes.

## make:module options

| Flag | Values / default | Effect |
| --- | --- | --- |
| name | required snake_case name | New directory under modules |
| `--type` | simple (default), domain, integration | Template structure |
| `--storage` | store (default), none, sql, mongo, redis | Repository selection |
| `--with-tests` / `--no-with-tests` | on by default | Generate service and API test pair |
| `--with-docs` / `--no-with-docs` | on by default | Generate module README |
| `--public` | off | Make the entire module router public |
| `--crud` | off | Generate POST, GET-by-key, PUT and DELETE |
| `--schema JSON_FILE` | unset | Read flat field map and enable CRUD |
| `--depends DEPENDS` | empty; repeatable | Declare existing module dependency |
| `--dry-run` | off | Plan and print destination paths without writing |

Names and field names match `[a-z][a-z0-9]*(?:_[a-z0-9]+)*`, maximum 40 characters, excluding Python keywords. Schema fields also reject Pydantic BaseModel attribute names and the model_ prefix. Existing destinations, duplicate/missing dependencies and symlinks are rejected by generation checks. Dry run may inspect the schema, manifests or migration history. SQL dry runs can produce different random revision names from actual generation. There is no force-overwrite option.

### Template matrix

| Template | Layout addition |
| --- | --- |
| simple | application DTO and service; HTTP routes |
| domain | domain/entities.py contains Pydantic Record, domain/exceptions.py contains DomainError |
| integration | application/gateway.py and infrastructure/client.py (injected async transport) |

All storage modes except none add repository ports, adapter, controller and injection code. SQL also adds model metadata and an initial revision. With none, the service is a synchronous ping returning pong. Integration adds a Gateway and ClientAdapter even with none; the default ping does not call the external service.

### Schema format

```bash
cat >/tmp/arx-contacts-fields.json <<'JSON'
{"full_name":"str","active":"bool","score":"int","balance":"float"}
JSON
arx make:module contacts --type domain --storage store --schema /tmp/arx-contacts-fields.json --dry-run
arx make:module contacts --type domain --storage store --schema /tmp/arx-contacts-fields.json
pytest -q modules/contacts
```

Use a nonempty JSON object whose values are exactly str, int, float or bool. It is a custom flat map, not the full JSON Schema specification. All fields are required by the generated Pydantic model. Extra fields and non-finite floats are rejected. Without a schema the default record has a single value: str field. CRUD or schema with storage none is rejected. Without CRUD, the only module endpoint is GET /api/v1/NAME/ping.

CRUD responses use ApiResponse[T]. POST generates a UUID hex key and returns 201 with data.key and data.record. GET returns the record; PUT creates or replaces it at the explicit key; DELETE returns true on successful deletion. Missing GET/DELETE return 404. Keys match `[a-zA-Z0-9._-]{1,96}`. Serialized payload size is limited to 60000 UTF-8 bytes. No list, search, PATCH, pagination, uniqueness rules or tenant filtering are generated.

### Dependencies and project setup

```bash
arx init ../my_product --dry-run
arx init ../my_product
cd ../my_product
uv sync --locked --extra dev
source .venv/bin/activate
arx make:module billing --type domain --storage sql
arx make:module notifications --type integration --storage none --depends billing
arx module:graph --format json
arx module:validate
arx doctor
```

Expected graph: `{"billing": [], "notifications": ["billing"]}`. Mermaid arrows point from a consumer to its dependencies. Graph/list use the static project scan, including disabled modules. Generation creates files exclusively and cleans up its own new files after ordinary write/format errors; if Ruff is installed it sorts imports and formats Python. Finish each generation before starting another, especially SQL revisions.

Init includes the kernel, CLI templates, initial SQL revision, base tests, lock file, README, deployment templates and bilingual guides. It excludes application modules, extra revisions, .env and Git history. Install dependencies separately.

## Validation and exit status

Validator checks Python syntax, literal Module manifests, graph cycles/missing dependencies, generated layout, explicit duplicate HTTP route decorators, declared public module imports (absolute and relative), inner-layer imports and presence of async Repository methods on Adapter. Missing generated test pairs produce warnings, not failures. Validation of a named module checks its own files and the project dependency graph; validate all modules to catch cross-module route collisions. Static analysis cannot establish behavioral correctness, full type signatures, dynamic imports, tenant isolation or every possible dynamic route conflict.

Doctor first validates, checks native storage compatibility for enabled modules, then imports the trusted application and constructs OpenAPI. It does not start lifespan or ping a database. `/ready` is the runtime connectivity check.

Typical successful output on an empty source tree: `OK: 0 modules` and `OK: application, configured modules and OpenAPI (offline)`. Exit code 0 indicates success; handled failures return 1, parser usage errors return 2. Unhandled library/import exceptions can also terminate nonzero. Use the accompanying diagnostic to fix the specific issue.

## Source reference

Implementation: `arx_cli/main.py` (parser and commands), `generate.py` (templates, schema, naming and writes), `validate.py` (AST checks), `templates/*.tpl` (generated code). Inspect actual usage with `arx COMMAND --help`. The additional architecture, development, persistence, deployment, testing and security guides are linked from the source README.
