"""Личные уведомления пользователя."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from core.security import DB, CurrentUser
from models.entities import Notification
from schemas.data import ID, NotificationOut

router = APIRouter(prefix="/notifications", tags=["Уведомления"])


async def get_notification(db: DB, user: CurrentUser, notification_id: int):
    item = await db.get(Notification, notification_id)
    if not item or item.user_id != user.id:
        raise HTTPException(404, "Уведомление не найдено")
    return item


@router.get("", response_model=list[NotificationOut])
async def list_notifications(db: DB, user: CurrentUser, unread_only: bool = False):
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    return (await db.scalars(query.order_by(Notification.id.desc()))).all()


@router.patch("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(notification_id: ID, db: DB, user: CurrentUser):
    item = await get_notification(db, user, notification_id)
    item.is_read = True
    await db.commit()
    return item


@router.delete("/{notification_id}", status_code=204)
async def delete_notification(notification_id: ID, db: DB, user: CurrentUser):
    item = await get_notification(db, user, notification_id)
    await db.delete(item)
    await db.commit()
