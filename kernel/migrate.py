"""One deployment step, never called during application startup."""

from pathlib import Path

from alembic.config import Config

from alembic import command
from kernel.config import Settings


def main() -> None:
    settings = Settings()
    if settings.backend in {"postgresql", "mysql"}:
        scripts = Path(__file__).parent / "migrations"
        if (scripts / "versions").is_dir():
            core = Config()
            core.set_main_option("script_location", str(scripts))
            command.upgrade(core, "head")
        command.upgrade(Config("alembic.ini"), "head")
    else:
        print(f"{settings.backend}: no SQL migrations")


if __name__ == "__main__":
    main()
