"""Обсуждение задачи доступно всем участникам доски."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from core.security import DB, CurrentUser
from models.entities import Comment
from schemas.data import ID, CommentCreate, CommentOut
from services.notifications import notify
from services.tasks import get_task

router = APIRouter(tags=["Комментарии"])


@router.post("/tasks/{task_id}/comments", status_code=201, response_model=CommentOut)
async def add_comment(task_id: ID, data: CommentCreate, db: DB, user: CurrentUser):
    task = await get_task(db, task_id, lock=True)
    comment = Comment(task_id=task.id, author_id=user.id, text=data.text)
    db.add(comment)
    notify(db, task, "Новый комментарий", user.id)
    await db.commit()
    return comment


@router.get("/tasks/{task_id}/comments", response_model=list[CommentOut])
async def list_comments(task_id: ID, db: DB, user: CurrentUser):
    await get_task(db, task_id)
    query = select(Comment).where(Comment.task_id == task_id).order_by(Comment.id)
    return (await db.scalars(query)).all()


@router.delete("/comments/{comment_id}", status_code=204)
async def delete_comment(comment_id: ID, db: DB, user: CurrentUser):
    comment = await db.get(Comment, comment_id)
    if not comment:
        raise HTTPException(404, "Комментарий не найден")
    if comment.author_id != user.id:
        raise HTTPException(403, "Только автор может удалить комментарий")
    await db.delete(comment)
    await db.commit()
