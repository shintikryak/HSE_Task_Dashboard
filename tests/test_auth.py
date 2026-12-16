"""Проверки авторизации, смены пароля и валидации."""

import pytest


def test_access_and_refresh(client, owner):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/tasks").status_code == 401
    assert (
        client.get("/tasks", headers={"Authorization": "Bearer broken"}).status_code
        == 401
    )
    tokens = owner["tokens"]
    refresh = {"refresh_token": tokens["refresh_token"]}
    assert (
        client.get(
            "/tasks", headers={"Authorization": "Bearer " + refresh["refresh_token"]}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/refresh", json={"refresh_token": tokens["access_token"]}
        ).status_code
        == 401
    )
    new = client.post("/auth/refresh", json=refresh).json()
    assert new["access_token"] != tokens["access_token"]
    assert (
        client.get(
            "/tasks", headers={"Authorization": "Bearer " + new["access_token"]}
        ).status_code
        == 200
    )


def test_password(client, owner):
    change = {"old_password": "wrong-password", "new_password": "new-password"}
    assert (
        client.post("/auth/password", json=change, headers=owner["headers"]).status_code
        == 403
    )
    change["old_password"] = "sample-password"
    assert (
        client.post("/auth/password", json=change, headers=owner["headers"]).status_code
        == 204
    )
    assert client.get("/tasks", headers=owner["headers"]).status_code == 401
    assert (
        client.post(
            "/auth/refresh", json={"refresh_token": owner["tokens"]["refresh_token"]}
        ).status_code
        == 401
    )
    data = {"login": owner["login"], "password": "sample-password"}
    assert client.post("/auth/login", json=data).status_code == 401
    data["password"] = "new-password"
    assert client.post("/auth/login", json=data).status_code == 200


def test_duplicate_user(client, owner):
    assert "password_hash" not in owner
    data = {
        "login": owner["login"].upper(),
        "first_name": "А",
        "last_name": "Б",
        "password": "sample-password",
    }
    assert client.post("/auth/register", json=data).status_code == 409


@pytest.mark.parametrize(
    "changes",
    [{"password": "short"}, {"login": "a b"}, {"first_name": "  "}, {"admin": True}],
)
def test_bad_input(client, changes):
    data = {
        "login": "demo",
        "password": "sample-password",
        "first_name": "Иван",
        "last_name": "Панов",
    }
    assert client.post("/auth/register", json={**data, **changes}).status_code == 422


def test_types(client, owner, task_type):
    headers = owner["headers"]
    types = client.get("/types", headers=headers).json()
    item = next(item for item in types if item["id"] == task_type)
    assert (
        client.post("/types", json={"name": item["name"]}, headers=headers).status_code
        == 409
    )
    assert (
        client.post("/types", json={"name": "  "}, headers=headers).status_code == 422
    )
