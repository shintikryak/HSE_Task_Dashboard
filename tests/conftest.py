"""Каждый запуск получает новую БД со своими миграциями."""

import asyncio
import os
import subprocess
from uuid import uuid4

import asyncpg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url


async def admin_query(address, query):
    connection = await asyncpg.connect(address)
    try:
        await connection.execute(query)
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def database():
    base = make_url(os.environ["DATABASE_URL"])
    admin = base.set(drivername="postgresql", database="postgres").render_as_string(
        hide_password=False
    )
    name = "test_" + uuid4().hex
    asyncio.run(admin_query(admin, f"CREATE DATABASE {name}"))
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv(
                "DATABASE_URL",
                base.set(database=name).render_as_string(hide_password=False),
            )
            patch.setenv("REDIS_URL", os.environ["REDIS_URL"].rsplit("/", 1)[0] + "/1")
            subprocess.run(["alembic", "upgrade", "head"], check=True)
            yield name
    finally:
        asyncio.run(admin_query(admin, f"DROP DATABASE {name} WITH (FORCE)"))


@pytest.fixture(scope="session")
def client(database):
    # Импортируем приложение только после выбора тестовой базы.
    from main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def account(client):
    def create():
        login = "u" + uuid4().hex[:10]
        credentials = {"login": login, "password": "sample-password"}
        result = client.post(
            "/auth/register",
            json={**credentials, "first_name": "Иван", "last_name": "Орлов"},
        )
        assert result.status_code == 201
        tokens = client.post("/auth/login", json=credentials).json()
        return {
            **result.json(),
            "headers": {"Authorization": "Bearer " + tokens["access_token"]},
            "tokens": tokens,
        }

    return create


@pytest.fixture
def owner(account):
    return account()


@pytest.fixture
def task_type(client, owner):
    response = client.post(
        "/types", headers=owner["headers"], json={"name": uuid4().hex}
    )
    assert response.status_code == 201
    return response.json()["id"]


@pytest.fixture
def create_task(client, owner, task_type):
    def create(**fields):
        data = {"title": "Подготовить отчёт", "type_id": task_type, **fields}
        response = client.post("/tasks", headers=owner["headers"], json=data)
        assert response.status_code == 201, response.text
        return response.json()

    return create
