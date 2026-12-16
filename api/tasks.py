"""Задачи, колонки канбана, персональные рекомендации и статистика."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from core.security import DB, CurrentUser
from models.entities import Status, Task, User
from schemas.data import ID, Statistics, TaskCreate, TaskOut, TaskUpdate
from services import tasks
from services.notifications import notify, wake_worker

router = APIRouter(prefix="/tasks", tags=["Доска"])
Limit = Annotated[int, Query(ge=1, le=100)]


@router.post("", response_model=TaskOut, status_code=201)
async def create_task(data: TaskCreate, db: DB, user: CurrentUser, request: Request):
    await tasks.check_type(db, data.type_id)
    people = await tasks.find_users(db, data.assignees)
    task = Task(
        **data.model_dump(exclude={"assignees"}), author_id=user.id, assignees=people
    )
    db.add(task)
    await db.flush()
    notify(db, task, "Новая задача", user.id)
    await db.commit()
    await wake_worker(request.app.state.redis)
    return task


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    db: DB,
    user: CurrentUser,
    status: Status | None = None,
    type_id: ID | None = None,
    author_id: ID | None = None,
    assignee_id: ID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: Limit = 20,
    offset: int = Query(0, ge=0, le=2147483647),
):
    """Фильтр status выбирает колонку доски. Даты относятся к созданию задачи."""
    query = select(Task).where(*tasks.period(date_from, date_to))
    if status:
        query = query.where(Task.status == status)
    if type_id:
        query = query.where(Task.type_id == type_id)
    if author_id:
        query = query.where(Task.author_id == author_id)
    if assignee_id:
        query = query.where(Task.assignees.any(User.id == assignee_id))
    query = (
        query.order_by(Task.created_at.desc(), Task.id.desc())
        .offset(offset)
        .limit(limit)
    )
    return (await db.scalars(query)).all()


@router.get("/statistics")
async def task_stats(
    db: DB,
    user: CurrentUser,
    user_id: ID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Statistics:
    return await tasks.statistics(db, user_id, date_from, date_to)


@router.get("/recommendations", response_model=list[TaskOut])
async def recommended_tasks(db: DB, user: CurrentUser, limit: Limit = 10):
    return await tasks.recommendations(db, user.id, limit)


@router.get("/{task_id}", response_model=TaskOut)
async def read_task(task_id: ID, db: DB, user: CurrentUser):
    return await tasks.get_task(db, task_id)


@router.patch("/{task_id}", response_model=TaskOut)
async def update_task(
    task_id: ID, data: TaskUpdate, db: DB, user: CurrentUser, request: Request
):
    task = await tasks.get_task(db, task_id, lock=True)
    previous = {person.id for person in task.assignees}
    await tasks.edit_task(db, task, user, data.model_dump(exclude_unset=True))
    notify(db, task, "Задача изменена", user.id, previous)
    await db.commit()
    await wake_worker(request.app.state.redis)
    return task


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: ID, db: DB, user: CurrentUser):
    task = await tasks.get_task(db, task_id, lock=True)
    if user.id != task.author_id:
        raise HTTPException(403, "Удалять задачу может только автор")
    notify(db, task, "Задача удалена", user.id)
    await db.flush()
    await db.delete(task)
    await db.commit()
