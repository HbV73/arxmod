"""One deployment step, never called during application startup."""

from alembic.config import Config

from alembic import command
from kernel.config import Settings


def main() -> None:
    settings = Settings()
    if settings.backend in {"postgresql", "mysql"}:
        command.upgrade(Config("alembic.ini"), "head")
    else:
        print(f"{settings.backend}: no SQL migrations")


if __name__ == "__main__":
    main()
