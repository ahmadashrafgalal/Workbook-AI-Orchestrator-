from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from workbook.modules.identity.models import AuthSession, User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def by_email(self, email: str) -> User | None:
        return await self.session.scalar(select(User).where(User.email == email.lower()))

    async def count(self) -> int:
        return await self.session.scalar(select(func.count()).select_from(User)) or 0

    async def count_admins(self) -> int:
        return (
            await self.session.scalar(
                select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True))
            )
            or 0
        )

    async def list(self) -> list[User]:
        return list(await self.session.scalars(select(User).order_by(User.created_at)))

    def add(self, user: User) -> None:
        self.session.add(user)

    async def delete(self, user: User) -> None:
        await self.session.delete(user)


class SessionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, session_id: uuid.UUID) -> AuthSession | None:
        return await self.session.get(AuthSession, session_id)

    async def by_token_hash(self, token_hash: str, *, for_update: bool = False) -> AuthSession | None:
        query = select(AuthSession).where(AuthSession.token_hash == token_hash)
        return await self.session.scalar(query.with_for_update() if for_update else query)

    async def by_previous_token_hash(self, token_hash: str, *, for_update: bool = False) -> AuthSession | None:
        query = select(AuthSession).where(AuthSession.previous_token_hash == token_hash)
        return await self.session.scalar(query.with_for_update() if for_update else query)

    def add(self, auth_session: AuthSession) -> None:
        self.session.add(auth_session)

    async def revoke_all_for_user(self, user_id: uuid.UUID, now: datetime) -> None:
        await self.session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
