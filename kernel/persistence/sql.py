from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import Column, String, Table, Text, delete, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from kernel.config import Settings
from kernel.db import Base

records = Table(
    "arxmod_records",
    Base.metadata,
    Column("record_key", String(160), primary_key=True),
    Column("payload", Text, nullable=False),
    mysql_collate="utf8mb4_bin",
    mysql_charset="utf8mb4",
)


class SQL:
    def __init__(self, s: Settings):
        self.mysql = s.backend == "mysql"
        driver = "mysql+asyncmy" if self.mysql else "postgresql+psycopg"
        url = driver + ":" + s.database_url.get_secret_value().split(":", 1)[1]
        options: dict[str, object] = {"connect_timeout": int(s.db_timeout)}
        if self.mysql and s.mysql_server_public_key is not None:
            from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey
            from cryptography.hazmat.primitives.serialization import load_pem_public_key

            key = s.mysql_server_public_key.strip().encode("ascii")
            if not isinstance(load_pem_public_key(key), RSAPublicKey):
                raise ValueError("Expected MySQL RSA public key")
            options["server_public_key"] = key
        self.engine = create_async_engine(
            url,
            pool_size=s.db_pool_size,
            max_overflow=0,
            pool_pre_ping=True,
            pool_recycle=1800,
            pool_timeout=s.db_timeout,
            hide_parameters=True,
            connect_args=options,
        )
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        async with self.sessions.begin() as session:
            yield session

    async def ping(self) -> None:
        async with self.engine.connect() as conn:
            await conn.execute(select(records.c.record_key).limit(0))

    async def put(self, key: str, value: str) -> None:
        params = dict(record_key=key, payload=value)
        async with self.transaction() as session:
            if self.mysql:
                await session.execute(
                    mysql_insert(records).values(**params).on_duplicate_key_update(payload=value)
                )
            else:
                await session.execute(
                    pg_insert(records)
                    .values(**params)
                    .on_conflict_do_update(index_elements=["record_key"], set_={"payload": value})
                )

    async def get(self, key: str) -> str | None:
        async with self.sessions() as session:
            return await session.scalar(
                select(records.c.payload).where(records.c.record_key == key)
            )

    async def delete(self, key: str) -> bool:
        async with self.engine.begin() as conn:
            result = await conn.execute(delete(records).where(records.c.record_key == key))
            return result.rowcount == 1

    async def close(self) -> None:
        await self.engine.dispose()
