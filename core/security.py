"""Вход по паролю и проверка двух видов JWT."""

from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from core.config import JWT_SECRET
from db.session import get_db
from models.entities import User
from schemas.data import Tokens

DB = Annotated[AsyncSession, Depends(get_db)]
bearer = HTTPBearer(auto_error=False)
hasher = PasswordHasher()


async def hash_password(password: str) -> str:
    # Не блокируем обработку других запросов вычислением хеша.
    return await run_in_threadpool(hasher.hash, password)


async def matches(user: User, password: str) -> bool:
    try:
        return await run_in_threadpool(hasher.verify, user.password_hash, password)
    except VerifyMismatchError:
        return False


def make_tokens(user: User) -> Tokens:
    def encode(kind: str, duration: timedelta) -> str:
        data = {
            "sub": str(user.id),
            "version": user.token_version,
            "kind": kind,
            "exp": datetime.now(timezone.utc) + duration,
            "jti": uuid4().hex,
        }
        return jwt.encode(data, JWT_SECRET, algorithm="HS256")

    return Tokens(
        access_token=encode("access", timedelta(minutes=30)),
        refresh_token=encode("refresh", timedelta(days=7)),
    )


async def token_user(db: DB, token: str, kind: str) -> User:
    error = HTTPException(401, "Недействительный токен")
    try:
        data = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "kind", "version"]},
        )
        user_id = int(data["sub"])
    except (jwt.InvalidTokenError, ValueError):
        raise error from None

    user = await db.get(User, user_id)
    if not user or data["kind"] != kind or user.token_version != data["version"]:
        raise error
    return user


async def current_user(
    db: DB, auth: HTTPAuthorizationCredentials | None = Depends(bearer)
) -> User:
    if not auth:
        raise HTTPException(401, "Требуется авторизация")
    return await token_user(db, auth.credentials, "access")


CurrentUser = Annotated[User, Depends(current_user)]
