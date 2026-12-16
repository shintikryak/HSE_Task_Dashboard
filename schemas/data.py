"""Входные данные и публичные ответы API."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from models.entities import Status

Login = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, pattern=r"^[a-zA-Z0-9._-]{3,40}$"
    ),
]
Password = Annotated[str, Field(min_length=8, max_length=128)]
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)
]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
ID = Annotated[int, Field(gt=0, le=2147483647)]
Assignees = Annotated[list[Login], Field(max_length=100)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*")
    @classmethod
    def reject_null_byte(cls, value):
        # PostgreSQL не принимает нулевой байт в текстовых полях.
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Недопустимый символ в строке")
        return value


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Credentials(Input):
    login: Login
    password: Password


class Register(Credentials):
    first_name: Name
    last_name: Name


class UserOut(Output):
    id: int
    login: str
    first_name: str
    last_name: str


class PasswordChange(Input):
    old_password: Password
    new_password: Password


class Refresh(Input):
    refresh_token: str


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class TypeCreate(Input):
    name: str = Field(min_length=1, max_length=80)
    model_config = ConfigDict(str_strip_whitespace=True)


class TypeOut(Output):
    id: int
    name: str


class TaskCreate(Input):
    title: Title
    description: str = Field(default="", max_length=5000)
    type_id: ID
    due_at: AwareDatetime | None = None
    assignees: Assignees = Field(default_factory=list)


class TaskUpdate(Input):
    title: Title | None = None
    description: str | None = Field(default=None, max_length=5000)
    type_id: ID | None = None
    due_at: AwareDatetime | None = None
    assignees: Assignees | None = None
    status: Status | None = None

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Укажите хотя бы одно изменение")
        for field in self.model_fields_set - {"due_at"}:
            if getattr(self, field) is None:
                raise ValueError(f"{field} не может быть null")
        return self


class TaskOut(Output):
    id: int
    title: str
    description: str
    type_id: int
    author_id: int
    status: Status
    created_at: datetime
    due_at: datetime | None
    completed_at: datetime | None
    assignees: list[UserOut]


class Statistics(BaseModel):
    total: int
    done: int
    percent: float


class CommentCreate(Input):
    text: str = Field(min_length=1, max_length=2000)
    model_config = ConfigDict(str_strip_whitespace=True)


class CommentOut(Output):
    id: int
    author_id: int
    task_id: int
    text: str
    created_at: datetime


class NotificationOut(Output):
    id: int
    task_id: int | None
    message: str
    is_read: bool
    created_at: datetime
