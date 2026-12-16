"""Работа доски, фильтров, статистики и рекомендаций."""

from uuid import uuid4


def test_permissions(client, owner, account, create_task):
    author = owner["headers"]
    person = account()
    worker = person["headers"]
    other = account()
    task = create_task(assignees=[person["login"]])
    url = f"/tasks/{task['id']}"
    assert client.get(url, headers=other["headers"]).json() == task
    assert client.delete(url, headers=worker).status_code == 403
    assert (
        client.patch(
            url, headers=worker, json={"status": "done", "title": "test"}
        ).status_code
        == 403
    )
    assert (
        client.patch(url, headers=other["headers"], json={"status": "done"}).status_code
        == 403
    )
    done = client.patch(url, headers=worker, json={"status": "done"}).json()
    assert done["completed_at"]
    updated = client.patch(
        url,
        headers=author,
        json={
            "title": "Проверка",
            "description": "Сделать заново",
            "status": "in_progress",
            "assignees": [other["login"], person["login"]],
            "due_at": "2037-01-01T04:30:00+03:00",
        },
    ).json()
    assert updated["completed_at"] is None
    assert updated["title"] == "Проверка"
    assert len(updated["assignees"]) == 2
    assert (
        client.patch(
            url, headers=author, json={"due_at": None, "assignees": []}
        ).json()["due_at"]
        is None
    )
    assert client.patch(url, headers=worker, json={"status": "done"}).status_code == 403
    assert client.delete(url, headers=author).status_code == 204
    assert client.get(url, headers=author).status_code == 404


def test_validation(client, owner, task_type, create_task):
    headers = owner["headers"]
    data = {"title": "A", "type_id": task_type}
    for invalid in [
        {"title": " "},
        {"description": "abc\x00"},
        {"title": "a" * 201},
        {"type_id": -1},
        {"type_id": 10**20},
        {"author_id": 3},
        {"due_at": "2030-01-01T00:00:00"},
        {"assignees": [owner["login"]] * 2},
    ]:
        assert (
            client.post("/tasks", headers=headers, json={**data, **invalid}).status_code
            == 422
        )
    for invalid in [{"type_id": 999999}, {"assignees": ["missing"]}]:
        assert (
            client.post("/tasks", headers=headers, json={**data, **invalid}).status_code
            == 404
        )
    task = create_task()
    url = f"/tasks/{task['id']}"
    for invalid in [
        {},
        {"status": "busy"},
        {"title": None},
        {"type_id": None},
        {"assignees": None},
    ]:
        assert client.patch(url, headers=headers, json=invalid).status_code == 422
    assert (
        client.patch(url, headers=headers, json={"type_id": 999999}).status_code == 404
    )
    for params in [
        {"limit": 101},
        {"offset": -1},
        {"date_from": "2026-04-04", "date_to": "2025-01-01"},
    ]:
        assert client.get("/tasks", headers=headers, params=params).status_code == 422


def test_filters_and_stats(client, owner, account, task_type, create_task):
    person = account()
    headers = owner["headers"]
    stats = "/tasks/statistics"
    params = {"user_id": person["id"]}
    assert client.get(stats, headers=headers, params=params).json()["percent"] == 0
    assert (
        client.get(stats, headers=headers, params={"user_id": 999999}).status_code
        == 404
    )
    first = create_task(assignees=[person["login"]])
    second = create_task(assignees=[person["login"]])
    day = first["created_at"][:10]
    filters = {
        "type_id": task_type,
        "author_id": owner["id"],
        "assignee_id": person["id"],
        "date_from": day,
        "date_to": second["created_at"][:10],
        "limit": 1,
    }
    assert client.get("/tasks", headers=headers, params=filters).json() == [second]
    assert client.get(
        "/tasks", headers=headers, params={**filters, "offset": 1}
    ).json() == [first]
    assert (
        client.get(
            "/tasks", headers=headers, params={**filters, "status": "done"}
        ).json()
        == []
    )
    client.patch(f"/tasks/{first['id']}", headers=headers, json={"status": "done"})
    assert client.get(stats, headers=headers, params=params).json() == {
        "total": 2,
        "done": 1,
        "percent": 50,
    }
    assert (
        client.get(
            stats, headers=headers, params={**params, "date_to": "2000-01-01"}
        ).json()["total"]
        == 0
    )


def test_recommendations(client, owner, account, create_task):
    worker = account()
    headers = owner["headers"]
    new_type = client.post(
        "/types", headers=headers, json={"name": uuid4().hex}
    ).json()["id"]
    for type_data in [{}, {}, {"type_id": new_type}]:
        task = create_task(assignees=[worker["login"]], **type_data)
        client.patch(f"/tasks/{task['id']}", headers=headers, json={"status": "done"})
    favorite = create_task()
    newest = create_task(type_id=new_type)
    create_task(assignees=[owner["login"]])
    url = "/tasks/recommendations?limit=2"
    assert client.get(url, headers=headers).json() == [newest, favorite]
    assert client.get(url, headers=worker["headers"]).json() == [favorite, newest]
