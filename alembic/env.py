"""Alembic подключается к той же базе, что и приложение."""

import asyncio

from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from core.config import DATABASE_URL
from models.entities import Base


def migrate(connection=None):
    context.configure(
        connection=connection, url=DATABASE_URL, target_metadata=Base.metadata
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online():
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        await connection.run_sync(migrate)
    await engine.dispose()


if context.is_offline_mode():
    migrate()
else:
    asyncio.run(run_online())
