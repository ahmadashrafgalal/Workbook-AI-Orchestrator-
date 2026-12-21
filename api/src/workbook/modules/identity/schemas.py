from datetime import datetime
from typing import Literal

from pydantic import Field

from workbook.core.schemas import Email, Entity, Name, Schema

RoleName = Literal["admin", "editor", "viewer"]


class SetupIn(Schema):
    name: Name
    email: Email
    password: str = Field(min_length=1, max_length=256)


class LoginIn(Schema):
    email: Email
    password: str = Field(min_length=1, max_length=256)


class UserCreateIn(SetupIn):
    role: RoleName = "viewer"


class UserUpdateIn(Schema):
    name: Name | None = None
    role: RoleName | None = None
    is_active: bool | None = None


class PasswordChangeIn(Schema):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class UserOut(Entity):
    name: str
    email: str
    role: str
    is_active: bool
    last_login_at: datetime | None


class MeOut(UserOut):
    permissions: list[str]


class TokenOut(Schema):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: MeOut
