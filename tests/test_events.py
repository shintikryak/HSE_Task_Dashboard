"""Изоляция личных уведомлений и доставка напоминаний."""

import time
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

from redis.exceptions import RedisError


def test_events(client, owner, account, create_task):
    author = owner["headers"]
    user = account()
    headers = user["headers"]
    task = create_task(assignees=[user["login"]])
    notes = "/notifications"
    result = client.get(notes, headers=headers).json()
    assert len(result) == 1 and result[0]["task_id"] == task["id"]
    url = f"{notes}/{result[0]['id']}"
    assert client.patch(url + "/read", headers=author).status_code == 404
    assert client.delete(url, headers=author).status_code == 404
    assert client.patch(url + "/read", headers=headers).json()["is_read"]
    assert client.get(notes + "?unread_only=true", headers=headers).json() == []
    assert client.delete(url, headers=headers).status_code == 204

    comments = f"/tasks/{task['id']}/comments"
    assert (
        client.post(comments, headers=headers, json={"text": "  "}).status_code == 422
    )
    comment = client.post(comments, headers=headers, json={"text": "В работе"}).json()
    assert client.get(comments, headers=author).json() == [comment]
    assert "комментарий" in client.get(notes, headers=author).json()[0]["message"]
    comment_url = f"/comments/{comment['id']}"
    assert client.delete(comment_url, headers=author).status_code == 403
    assert client.delete(comment_url, headers=headers).status_code == 204
    assert client.delete(comment_url, headers=headers).status_code == 404
    assert client.delete(f"/tasks/{task['id']}", headers=author).status_code == 204
    assert client.get(notes, headers=headers).json()[0]["task_id"] is None


def test_reminder(client, owner, create_task):
    due = (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat()
    task = create_task(due_at=due)
    for _ in range(50):
        notes = client.get("/notifications", headers=owner["headers"]).json()
        if notes:
            break
        time.sleep(0.1)
    assert len(notes) == 1
    assert notes[0]["task_id"] == task["id"]
    assert "суток" in notes[0]["message"]


def test_task_saved_when_publishing_fails(client, owner, create_task, monkeypatch):
    unavailable = AsyncMock(side_effect=RedisError("Нет подключения"))
    monkeypatch.setattr(client.app.state.redis, "publish", unavailable)
    task = create_task()
    unavailable.assert_awaited_once()
    assert client.get(f"/tasks/{task['id']}", headers=owner["headers"]).json() == task
