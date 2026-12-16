"""Проверка прав, назначение участников и запросы к общей доске."""

from datetime import date, datetime, time, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.entities import Status, Task, TaskType, User, task_users
from schemas.data import Statistics


async def get_task(db: AsyncSession, task_id: int, lock: bool = False) -> Task:
    task = await db.get(Task, task_id, with_for_update=lock)
    if task is None:
        raise HTTPException(404, "Задача не найдена")
    return task


async def check_type(db: AsyncSession, type_id: int):
    if not await db.get(TaskType, type_id):
        raise HTTPException(404, "Тип не найден")


async def find_users(db: AsyncSession, logins: list[str]) -> list[User]:
    if len(set(logins)) != len(logins):
        raise HTTPException(422, "Логины не должны повторяться")
    users = await db.scalars(
        select(User).where(User.login.in_(logins)).order_by(User.id)
    )
    people = list(users)
    if len(people) != len(logins):
        raise HTTPException(404, "Исполнитель не найден")
    return people


async def edit_task(db: AsyncSession, task: Task, user: User, changes: dict):
    if task.author_id != user.id:
        if user not in task.assignees or set(changes) != {"status"}:
            raise HTTPException(
                403, "Только автор может изменять задачу. Исполнителю доступен статус"
            )
    if "type_id" in changes:
        await check_type(db, changes["type_id"])
    if "assignees" in changes:
        task.assignees = await find_users(db, changes.pop("assignees"))
    if "status" in changes and task.status != changes["status"]:
        task.completed_at = (
            datetime.now(timezone.utc) if changes["status"] == Status.done else None
        )
    if "due_at" in changes and task.due_at != changes["due_at"]:
        task.reminded = False
    for field, value in changes.items():
        setattr(task, field, value)


def period(start: date | None, end: date | None) -> list:
    # Обе даты входят в период. Границы считаем по UTC.
    if start and end and start > end:
        raise HTTPException(422, "Неверный период")
    filters = []
    if start:
        filters.append(
            Task.created_at >= datetime.combine(start, time.min, timezone.utc)
        )
    if end and end < date.max:
        filters.append(
            Task.created_at
            < datetime.combine(end + timedelta(days=1), time.min, timezone.utc)
        )
    return filters


async def statistics(
    db: AsyncSession, user_id: int | None, start: date | None, end: date | None
) -> Statistics:
    query = select(
        func.count(Task.id), func.count(Task.id).filter(Task.status == Status.done)
    ).where(*period(start, end))
    if user_id is not None:
        if not await db.get(User, user_id):
            raise HTTPException(404, "Пользователь не найден")
        query = query.where(Task.assignees.any(User.id == user_id))
    total, done = (await db.execute(query)).one()
    return Statistics(
        total=total, done=done, percent=round(100 * done / total, 2) if total else 0
    )


async def recommendations(db: AsyncSession, user_id: int, limit: int):
    # Считаем выполненные задачи каждого типа для текущего исполнителя.
    history = (
        select(Task.type_id, func.count().label("score"))
        .join(task_users)
        .where(task_users.c.user_id == user_id, Task.status == Status.done)
        .group_by(Task.type_id)
        .subquery()
    )
    # Без истории все оценки нулевые. Сначала показываем свежие задачи.
    query = (
        select(Task)
        .outerjoin(history, history.c.type_id == Task.type_id)
        .where(Task.status == Status.planned, ~Task.assignees.any())
        .order_by(
            func.coalesce(history.c.score, 0).desc(),
            Task.created_at.desc(),
            Task.id.desc(),
        )
        .limit(limit)
    )
    return (await db.scalars(query)).all()
