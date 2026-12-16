"""Регистрация, вход и управление доступом."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core.security import (
    DB,
    CurrentUser,
    hash_password,
    make_tokens,
    matches,
    token_user,
)
from models.entities import User
from schemas.data import Credentials, PasswordChange, Refresh, Register, Tokens, UserOut

router = APIRouter(prefix="/auth", tags=["Авторизация"])


@router.post("/register", response_model=UserOut, status_code=201)
async def register(data: Register, db: DB):
    user = User(
        **data.model_dump(exclude={"password"}),
        password_hash=await hash_password(data.password),
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Логин занят") from None
    return user


@router.post("/login")
async def login(data: Credentials, db: DB) -> Tokens:
    user = await db.scalar(select(User).where(User.login == data.login))
    if not user or not await matches(user, data.password):
        raise HTTPException(401, "Неверный логин или пароль")
    return make_tokens(user)


@router.post("/refresh")
async def refresh(data: Refresh, db: DB) -> Tokens:
    return make_tokens(await token_user(db, data.refresh_token, "refresh"))


@router.post("/password", status_code=204)
async def change_password(data: PasswordChange, db: DB, user: CurrentUser):
    if not await matches(user, data.old_password):
        raise HTTPException(403, "Неверный текущий пароль")
    user.password_hash = await hash_password(data.new_password)
    # После смены пароля старые access и refresh перестают работать.
    user.token_version += 1
    await db.commit()
