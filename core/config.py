"""Настройки локального запуска и Docker Compose."""

import os
import secrets

DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql+asyncpg://tasks:local_task_password@localhost/tasks"
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
# Без .env ключ действует до перезапуска процесса.
JWT_SECRET = os.getenv("JWT_SECRET") or secrets.token_hex(32)
