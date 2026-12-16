"""Общий справочник типов задач."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core.security import DB, CurrentUser
from models.entities import TaskType
from schemas.data import TypeCreate, TypeOut

router = APIRouter(prefix="/types", tags=["Типы задач"])


@router.get("", response_model=list[TypeOut])
async def list_types(db: DB, user: CurrentUser):
    return (await db.scalars(select(TaskType).order_by(TaskType.name))).all()


@router.post("", response_model=TypeOut, status_code=201)
async def create_type(data: TypeCreate, db: DB, user: CurrentUser):
    task_type = TaskType(name=data.name)
    db.add(task_type)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Такой тип уже существует") from None
    return task_type
