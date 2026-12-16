"""Точка входа сервиса."""

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text

from api import auth, comments, notifications, tasks, types
from core.config import REDIS_URL
from db.session import engine
from services.notifications import reminder_loop


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis.from_url(
        REDIS_URL, socket_connect_timeout=2, socket_timeout=5
    )
    worker = asyncio.create_task(reminder_loop(app.state.redis))
    try:
        yield
    finally:
        worker.cancel()
        with suppress(asyncio.CancelledError):
            await worker
        await app.state.redis.aclose()
        await engine.dispose()


app = FastAPI(title="Доска задач команды", version="1.0", lifespan=lifespan)
for module in (auth, types, tasks, comments, notifications):
    app.include_router(module.router)


@app.get("/health", tags=["Сервис"])
async def health():
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    return {"status": "ok"}
