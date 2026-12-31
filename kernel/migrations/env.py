"""Run only the core revision chain, independently of product models."""

import asyncio

from alembic import context
from kernel.config import Settings
from kernel.persistence.sql import SQL


def migrate(connection):
    context.configure(connection=connection, version_table="arxmod_core_version")
    with context.begin_transaction():
        context.run_migrations()


async def run():
    db = SQL(Settings())
    try:
        async with db.engine.connect() as conn:
            await conn.run_sync(migrate)
    finally:
        await db.close()


asyncio.run(run())
