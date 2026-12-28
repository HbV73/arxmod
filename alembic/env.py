import asyncio

from alembic import context
from kernel.config import Settings
from kernel.db import Base
from kernel.extensions.plugins import installed
from kernel.modules.registry import discover, ordered
from kernel.persistence.sql import SQL


def include_object(obj, name, kind, reflected, compare_to):
    # A disabled module or another application might own the table.
    return not (kind == "table" and reflected and compare_to is None)


def migrate(connection):
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        include_object=include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


async def main():
    s = Settings()
    if s.backend not in {"postgresql", "mysql"}:
        raise RuntimeError("Alembic requires PostgreSQL or MySQL")
    for mod in ordered([*discover(s.enabled_modules), *installed(s.enabled_extensions)]):
        if mod.load_models:
            mod.load_models()
    db = SQL(s)
    try:
        if context.is_offline_mode():
            context.configure(
                dialect_name=s.backend, literal_binds=True, target_metadata=Base.metadata
            )
            with context.begin_transaction():
                context.run_migrations()
        else:
            async with db.engine.connect() as conn:
                await conn.run_sync(migrate)
    finally:
        await db.close()


asyncio.run(main())
