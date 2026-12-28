from sqlalchemy import delete, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert

from kernel.persistence.sql import SQL

from .models import records


class Adapter:
    def __init__(self, db: SQL):
        self.db = db

    async def get(self, key: str) -> str | None:
        async with self.db.sessions() as session:
            return await session.scalar(select(records.c.payload).where(records.c.id == key))

    async def put(self, key: str, value: str) -> None:
        async with self.db.transaction() as session:
            if self.db.mysql:
                mysql = mysql_insert(records).values(id=key, payload=value)
                await session.execute(mysql.on_duplicate_key_update(payload=value))
            else:
                pg = pg_insert(records).values(id=key, payload=value)
                await session.execute(
                    pg.on_conflict_do_update(index_elements=["id"], set_={"payload": value})
                )

    async def delete(self, key: str) -> bool:
        async with self.db.engine.begin() as conn:
            result = await conn.execute(delete(records).where(records.c.id == key))
            return result.rowcount == 1
