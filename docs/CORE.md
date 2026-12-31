# Independent core · ArxMod 0.6

[فارسی](fa/CORE.md) · [Getting started](START.md)

Use Python 3.11+ and the standalone launcher. The framework repository builds the CLI, starter templates and a separate pure Python wheel. A release publishes the wheel alongside the CLI and lists both in SHA256SUMS. The installer and self-update commands update only the launcher. Each CLI carries the matching starter and wheel so creating a project needs no second download. Installing application dependencies still needs a package cache or network.

```bash
arx new arxflow --preset saas
cd arxflow
arx version
arx core:version
arx up
arx test
```

## Ownership

- Your project owns modules, api_server, tests, configuration and alembic/versions. Never add a local kernel package. It would shadow the installed wheel.
- Commit arx.toml, pyproject.toml, uv.lock and vendor/*.whl together. The wheel is a versioned dependency, not an editable checkout. The wheel contains readable Python source. Existing imports from kernel continue to work. Python tooling uses uv sources. A plain pip install looking only at PyPI cannot resolve this private pin.
- .arx.json records starter choices at creation. arx.toml records the pinned core and SHA256. The CLI reports pinned versions. A running service needs a rebuild or sync to use new pins. The generated product test compares the installed distribution with the pin.
- Keep .env and .env.db private. Run arx setup after cloning a new development copy. For existing database volumes restore the matching credentials instead.
- arx init remains a framework-source copy command. Use arx new to obtain a managed project.

## Check, upgrade and return

Work on a clean branch. Back up the DB and service volumes. Run arx test before making changes. Replace X.Y.Z below with a published, newer stable core version.

```bash
arx core:check
arx core:check --version X.Y.Z
arx core:upgrade --version X.Y.Z --dry-run
arx core:upgrade --version X.Y.Z
git status --short
git diff -- arx.toml pyproject.toml uv.lock
arx test
arx restart
arx status
```

Check without a version uses the latest GitHub release. When the current version matches, it verifies the local wheel. Check and dry-run can download files in memory but never modify the project. Offline checks and upgrades accept all three options together, for example `arx core:upgrade --version X.Y.Z --wheel /trusted/core.whl --sha256 HEX --dry-run`. Obtain the digest independently from a trusted source. The remote path checks the release checksum and relies on the release publisher.

Automatic upgrades require the same declared API and schema contract, Python requirement, SQL revision files and dependency requirements. A mismatch stops the upgrade for manual review. These checks do not prove application compatibility. Run product tests before restarting. For local mode use arx setup, arx test and restart the local processes instead of arx restart.

```bash
arx core:rollback --dry-run
arx core:rollback
arx test
arx restart
```

Rollback re-pins one previous verified wheel kept in vendor. It never downgrades a database, removes newer wheel files or reverts product edits. For earlier states use a reviewed Git revision and matching database backups. Avoid concurrent edits of project metadata.

## Database ownership

On fresh SQL installations arx migrate runs the core revision chain inside the wheel first (arxmod_core_version), then the product chain (alembic_version). arx up performs this step too. Direct alembic commands inside the product operate only on the product chain. Keep the two chains independent. MongoDB and Redis skip SQL migrations.

## Moving from 0.5.x

Automatic conversion of copied kernels is unsupported. Create a fresh project alongside the old one. Review custom changes, move business modules and tests, configure secrets separately and reconcile product dependencies. Do not copy the old kernel, CLI, lock or base SQL revision. For existing SQL data, review both revision histories and test a schema and data migration on a restored copy before cutover. Running a new starter directly on an old database can conflict with existing tables.
