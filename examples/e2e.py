"""Сквозной сценарий через HTTP. Запускать только на тестовой базе."""

from uuid import uuid4

import httpx


def scenario(base_url: str):
    with httpx.Client(base_url=base_url, timeout=10) as client:

        def register():
            login = "test_" + uuid4().hex[:8]
            data = {"login": login, "password": uuid4().hex}
            response = client.post(
                "/auth/register",
                json={**data, "first_name": "Анна", "last_name": "Иванова"},
            )
            response.raise_for_status()
            token = (
                client.post("/auth/login", json=data)
                .raise_for_status()
                .json()["access_token"]
            )
            return response.json(), {"Authorization": f"Bearer {token}"}

        _, author = register()
        user, executor = register()
        category = (
            client.post(
                "/types", headers=author, json={"name": "Отчёты " + uuid4().hex[:6]}
            )
            .raise_for_status()
            .json()
        )
        data = {
            "title": "Составить отчёт",
            "type_id": category["id"],
            "assignees": [user["login"]],
        }
        task = (
            client.post("/tasks", headers=author, json=data).raise_for_status().json()
        )
        url = f"/tasks/{task['id']}"
        assert (
            client.get("/notifications", headers=executor).json()[0]["task_id"]
            == task["id"]
        )
        for status in ("in_progress", "done"):
            response = client.patch(url, headers=executor, json={"status": status})
            assert response.raise_for_status().json()["status"] == status
        stats = client.get(
            "/tasks/statistics", params={"user_id": user["id"]}, headers=author
        )
        assert stats.raise_for_status().json()["percent"] == 100
        assert client.delete(url, headers=author).status_code == 204
