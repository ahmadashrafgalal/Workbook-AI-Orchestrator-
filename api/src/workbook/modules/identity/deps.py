"""Authentication & authorization dependencies for console routes."""

import uuid
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request

from workbook.core.config import get_settings
from workbook.core.errors import Forbidden, Unauthorized
from workbook.core.http import DbSession, client_ip
from workbook.core.ratelimit import get_rate_limiter
from workbook.core.security import decode_access_token
from workbook.modules.audit.service import Actor
from workbook.modules.identity.models import User
from workbook.modules.identity.permissions import Permission, permissions_for
from workbook.modules.identity.service import IdentityService


@dataclass
class Principal:
    user: User
    session_id: uuid.UUID
    actor: Actor

    @property
    def permissions(self) -> frozenset[Permission]:
        return permissions_for(self.user.role)

    def can(self, permission: Permission) -> bool:
        return permission in self.permissions


def bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header[:7].lower() == "bearer ":
        return header[7:].strip() or None
    return None


async def get_principal(request: Request, session: DbSession) -> Principal:
    token = bearer_token(request)
    claims = decode_access_token(token) if token else None
    if claims is None:
        raise Unauthorized("Not authenticated")
    user = await IdentityService(session).authenticate(claims.user_id, claims.session_id)
    await get_rate_limiter().hit(f"console:{user.id}", get_settings().console_rate_limit, 60)
    return Principal(user=user, session_id=claims.session_id, actor=Actor(user.id, user.email, client_ip(request)))


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def require(permission: Permission):
    """Dependency factory: `principal: Annotated[Principal, Depends(require(Permission.X))]`."""

    async def checker(principal: CurrentPrincipal) -> Principal:
        if not principal.can(permission):
            raise Forbidden("You don't have permission to do this")
        return principal

    return Depends(checker)


def client_actor(request: Request) -> Actor:
    """Actor for unauthenticated requests (login, setup)."""
    return Actor(user_id=None, label="anonymous", ip_address=client_ip(request))
