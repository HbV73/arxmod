# ArxMod 0.6.1 · Create a project

[Core lifecycle and migration ownership](CORE.md) · In generated products kernel paths refer to the installed wheel. Use `arx migrate` for both SQL histories.

[فارسی](fa/START.md) · [Generators and validation](CLI.md)

## Install or update without cloning

On Linux or WSL use Bash, curl and Python 3.11+. Run this as the account that will use arx. The public release must exist. Download the installer first if you want to inspect it.

```bash
curl -qfsSL --proto '=https' --proto-redir '=https' https://github.com/HbV73/arxmod/releases/latest/download/install.sh -o arx-install.sh
less arx-install.sh
bash arx-install.sh
export PATH="$HOME/.local/bin:$PATH"
arx version
```

Use `bash arx-install.sh --version 0.6.1` to pin a published release. Add `--no-path` to skip the Bash startup entry. For non-Bash shells set PATH yourself. The repository's install.sh forwards to the latest release installer. Downloads require access to GitHub and its asset hosts. Only releases containing the expected checksum manifest are supported.

| Command | Behavior |
| --- | --- |
| arx update:check | Compare the launcher with the latest release. No changes. |
| arx self-update | Install only a newer version. |
| arx self-update --version 0.6.1 | Explicitly install that exact version, including a reinstall or downgrade. |
| arx uninstall | Confirm removal of the installed launcher. Use --yes for automation. |

Self-management targets only ~/.local/bin/arx. A virtual environment may shadow that command. Use the full path if needed. PATH entries, Docker volumes and existing projects remain intact. Update the CLI separately from project code. The installer checks the versioned archive against SHA256SUMS and runs its version command before replacing the launcher. Checksums from the same release detect corruption but do not independently authenticate the publisher. Use trusted releases only. For manual installation download arx-0.6.1.pyz and SHA256SUMS from the same release and verify with `grep '  arx-0[.]6[.]1[.]pyz$' SHA256SUMS | sha256sum -c -` before using install.

## Build from source or install a local archive

Use Python 3.11+, Git and Docker with Compose v2 on Linux or WSL. Run as your normal development user with Docker access. From a clean framework checkout, build with `python3 build_cli.py` and install the launcher below. If you already have the standalone archive, substitute its path and skip the build. No host uv or repository checkout is required to use the archive.

```bash
install -Dm755 dist/arx-0.6.1.pyz "$HOME/.local/bin/arx"
export PATH="$HOME/.local/bin:$PATH"
arx version
arx new arxflow --preset saas
cd arxflow
arx up
```

The first build needs registry and package downloads. Open the printed local /docs address. The port is dynamic. Run `arx status` to find it again. Create a first module with `arx make:module contacts`, check it with `arx module:validate`, then run `arx restart`. Use store or none storage with tenancy. See [Services](SERVICES.md) for trusted account creation with an organization. There is no default administrator, public registration or preconfigured role grant.

## Creation options

Use a new lowercase directory name with letters, digits and internal hyphens, starting with a letter, up to 48 characters. Run the standalone launcher from the parent directory. The source CLI can generate a project from the framework root. An interactive terminal prompts for missing choices when no preset is given.

- `--preset minimal` enables no services. This is the unattended default.
- `website` enables accounts, RBAC, cache, files and rate limits.
- `ecommerce` and `lms` add events, jobs, scheduling, audit and in-app notifications. Both are infrastructure presets without product modules.
- `saas` adds tenant isolation to those services.
- `--db postgresql` is the default. Alternatives are `mysql`, `mongodb` and `redis`. Selection configures a new database. It does not convert data.
- `--docker` and `--git` default on. Use `--no-git` to skip initializing main. No remote, commit or push is created.
- `--dry-run` prints the plan. `--no-interaction` suppresses prompts. `--install` builds API and tooling images or syncs local dependencies. `--start` starts the app. A failed external command leaves the newly created project available for retry.

## Run inside the generated project

| Command | Behavior |
| --- | --- |
| arx setup | Create missing local configuration on a fresh checkout. Preserve existing settings. In local mode also sync dependencies. |
| arx up | Wait for the DB, read the MySQL public key when needed, run migrations, start the API and optional worker and wait for readiness. |
| arx down / arx restart | Stop without removing volumes, or stop and bring up again. |
| arx status / arx logs | List containers or show the last 100 log lines per service. |
| arx serve | Start and follow API logs in Docker. Ctrl+C stops following. Locally run Uvicorn with reload. |
| arx migrate / arx worker | Apply SQL migrations (no SQL step for MongoDB or Redis) or run a jobs worker. |
| arx test / arx lint / arx format | Run pytest, Ruff checks or in-place Ruff formatting. The tools image mounts your project writable. |
| arx doctor | Validate the project and OpenAPI. The archive uses the project runtime. |
| arx config:show / arx feature:list | Show creation choices and local flags, or list flags. Connection strings and tokens are omitted. |
| arx feature:enable jobs / arx feature:disable jobs | Edit the single FEATURES JSON line in .env. Restart to apply. Enable jobs before scheduler and accounts or configured auth before RBAC. Tenancy changes require a data migration and are blocked. |
| arx version | Print launcher version. The generated product starts at 0.1.0. |

With `--no-docker`, install uv, provision your own DB, update DATABASE_URL in .env, then run `arx setup`, `arx migrate`, `arx serve` and optionally `arx worker` in another terminal. Docker lifecycle commands are unavailable. Use the standalone executable outside activated virtual environments to avoid a different arx taking precedence.

## Development boundaries

.arx.json records creation options. Feature changes are local. Keep .env and .env.db private and back them up together. Restore both for an existing database, as new credentials cannot unlock an existing volume. If only one is present setup stops. Compose scopes volumes by absolute project path. Moving the directory changes that scope. Only the API is published on loopback. Development credentials and the local MongoDB root account are for disposable development only. Services and jobs use separate single-host SQLite files. See [deployment](DEPLOYMENT.md) before deploying. Generated projects pin an independent core wheel. Replacing the launcher does not upgrade existing projects.

The standalone launcher runs doctor, make:migration and make:module --storage sql in the tools container or local uv environment. Place SQL schema input files under the project and use relative paths.

## Concurrent startup in 0.6.1

The worker prints `ArxMod worker ready` after opening the shared local stores. Schema initialization acquires a write reservation before any DDL and waits up to 60 seconds for a busy database. A persistent lock still fails visibly. New development projects give the API a 120-second startup grace period. Core upgrades leave existing Compose files unchanged. Keep both SQLite files on a local volume. Do not remove database files or volumes to clear locks.
