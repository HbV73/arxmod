from __future__ import annotations

import argparse
import asyncio

from kernel.config import get_settings
from kernel.persistence.engine import create_engine_from_settings
from kernel.persistence.session import get_session_factory
from modules.auth.application.service import bootstrap_admin
from modules.auth.infrastructure.repository import SqlAlchemyAuthRepository


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bootstrap first admin user (fails if any user already exists).",
    )
    parser.add_argument("--username", required=True, help="Admin username (email/mobile/string)")
    parser.add_argument("--password", required=True, help="Admin password (min length 10)")
    parser.add_argument("--full-name", required=True, help="Admin full name")
    return parser.parse_args()


async def _async_main() -> int:
    args = parse_args()
    settings = get_settings()
    engine = create_engine_from_settings(settings)
    session_factory = get_session_factory(engine)
    async with session_factory() as db:
        repo = SqlAlchemyAuthRepository(db)
        result = await bootstrap_admin(
            repo,
            username=args.username,
            password=args.password,
            full_name=args.full_name,
        )
    await engine.dispose()
    print(f"Admin bootstrap completed: user_id={result['user_id']}, username={result['username']}")
    return 0


def main() -> int:
    return asyncio.run(_async_main())


if __name__ == "__main__":
    raise SystemExit(main())
