"""Уведомления сохраняются в БД. Redis будит обработчик напоминаний."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from db.session import Session, engine
from models.entities import Notification, Status, Task

# Каналы Pub/Sub общие для всех индексов Redis. Отделяем тестовую БД.
CHANNEL = f"board:{engine.url.database}:changes"
TIMER = "board:next_check"
logger = logging.getLogger(__name__)


def notify(
    db: AsyncSession,
    task: Task,
    event: str,
    actor_id: int | None = None,
    previous: set[int] | None = None,
):
    # Автор и исполнители получают по одной записи, кроме инициатора.
    recipients = {task.author_id, *(person.id for person in task.assignees)}
    recipients.update(previous or set())
    for user_id in recipients:
        if user_id != actor_id:
            db.add(
                Notification(
                    user_id=user_id, task_id=task.id, message=f"{event}: {task.title}"
                )
            )


async def wake_worker(redis: Redis):
    try:
        await redis.publish(CHANNEL, "changed")
    except RedisError:
        # Задача уже записана. Обработчик догонит изменения после восстановления Redis.
        logger.warning("Redis временно недоступен")


async def remind():
    now = datetime.now(timezone.utc)
    async with Session() as db:
        tasks = await db.scalars(
            select(Task)
            .where(
                Task.status != Status.done,
                Task.reminded.is_(False),
                Task.due_at > now,
                Task.due_at <= now + timedelta(hours=24),
            )
            .with_for_update(skip_locked=True)
        )
        for task in tasks:
            notify(db, task, "До срока осталось не более суток")
            task.reminded = True
        await db.commit()


async def reminder_loop(redis: Redis):
    while True:
        try:
            async with redis.pubsub() as events:
                await events.subscribe(CHANNEL)
                await remind()
                while True:
                    event = await events.get_message(
                        ignore_subscribe_messages=True, timeout=2
                    )
                    # TTL задаёт интервал фоновой проверки. Изменения проверяем сразу.
                    if event or await redis.set(TIMER, "1", nx=True, ex=60):
                        await remind()
        except (RedisError, SQLAlchemyError, OSError):
            logger.exception("Не удалось проверить сроки. Повтор через 5 секунд")
            await asyncio.sleep(5)
