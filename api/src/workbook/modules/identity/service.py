import uuid
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from workbook.core.config import get_settings
from workbook.core.db import utcnow
from workbook.core.errors import Conflict, Forbidden, NotFound, Unauthorized, ValidationFailed
from workbook.core.ratelimit import get_rate_limiter
from workbook.core.security import (
    create_access_token,
    generate_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from workbook.modules.audit.service import Actor, AuditService
from workbook.modules.identity.models import AuthSession, User
from workbook.modules.identity.permissions import Role
from workbook.modules.identity.repository import SessionRepository, UserRepository

LOGIN_WINDOW_SECONDS = 15 * 60


REFRESH_GRACE = timedelta(seconds=20)


@dataclass
class IssuedTokens:
    user: User
    access_token: str
    expires_in: int
    refresh_token: str | None  # None: keep the client's current refresh cookie
    refresh_expires_in: int


def validate_password_strength(password: str, email: str = "") -> None:
    min_len = get_settings().password_min_length
    if len(password) < min_len:
        raise ValidationFailed(f"Password must be at least {min_len} characters")
    classes = sum(
        [
            any(c.islower() for c in password),
            any(c.isupper() for c in password),
            any(c.isdigit() for c in password),
            any(not c.isalnum() for c in password),
        ]
    )
    if classes < 2:
        raise ValidationFailed("Password must mix letters with numbers or symbols")
    if email and email.split("@")[0].lower() in password.lower():
        raise ValidationFailed("Password must not contain your email name")


class IdentityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.sessions = SessionRepository(session)
        self.audit = AuditService(session)

    # ---------- setup & authentication ----------

    async def is_setup_done(self) -> bool:
        return await self.users.count() > 0

    async def setup(self, name: str, email: str, password: str, client: Actor, user_agent: str | None) -> IssuedTokens:
        if await self.is_setup_done():
            raise Conflict("Setup has already been completed")
        validate_password_strength(password, email)
        user = User(name=name, email=email, password_hash=hash_password(password), role=Role.ADMIN)
        self.users.add(user)
        await self.session.flush()
        self.audit.record(
            Actor(user.id, user.email, client.ip_address), "setup.completed", target_type="user", target_id=user.id
        )
        return await self._issue(user, client, user_agent)

    async def login(self, email: str, password: str, client: Actor, user_agent: str | None) -> IssuedTokens:
        limiter = get_rate_limiter()
        limit_key = f"login:{client.ip_address}:{email}"
        await limiter.hit(limit_key, get_settings().login_rate_limit, LOGIN_WINDOW_SECONDS)

        user = await self.users.by_email(email)
        valid = verify_password(password, user.password_hash if user else None)
        if not user or not valid or not user.is_active:
            self.audit.record(client, "auth.login_failed", target_type="user", email=email)
            await self.session.commit()
            raise Unauthorized("Invalid email or password")

        await limiter.reset(limit_key)
        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
        user.last_login_at = utcnow()
        self.audit.record(
            Actor(user.id, user.email, client.ip_address), "auth.login", target_type="user", target_id=user.id
        )
        return await self._issue(user, client, user_agent)

    async def refresh(self, refresh_token: str, client: Actor) -> IssuedTokens:
        """Rotate the refresh token.

        The session row is locked so concurrent refreshes serialize. A request presenting the token
        that was rotated out less than REFRESH_GRACE ago (two tabs, a reload mid-refresh) gets a new
        access token without another rotation; an older replay means the token leaked, so the whole
        session is revoked.
        """
        token_hash = hash_token(refresh_token)
        now = utcnow()
        auth_session = await self.sessions.by_token_hash(token_hash, for_update=True)

        if auth_session is None:
            previous = await self.sessions.by_previous_token_hash(token_hash, for_update=True)
            if previous is None or previous.revoked_at is not None:
                raise Unauthorized("Session expired")
            rotated_at = previous.last_used_at or previous.created_at
            if now - rotated_at <= REFRESH_GRACE and previous.expires_at > now:
                user = await self._active_user(previous.user_id)
                access, expires_in = create_access_token(user.id, previous.id, user.role)
                await self.session.commit()
                return IssuedTokens(user, access, expires_in, None, self._refresh_ttl_seconds())
            previous.revoked_at = now
            self.audit.record(
                Actor(previous.user_id, "", client.ip_address),
                "auth.refresh_reuse_detected",
                target_type="session",
                target_id=previous.id,
            )
            await self.session.commit()
            raise Unauthorized("Session expired")

        if auth_session.revoked_at or auth_session.expires_at <= now:
            raise Unauthorized("Session expired")
        user = await self._active_user(auth_session.user_id)

        new_token = generate_token()
        auth_session.previous_token_hash = auth_session.token_hash
        auth_session.token_hash = hash_token(new_token)
        auth_session.last_used_at = now
        auth_session.ip_address = client.ip_address
        access, expires_in = create_access_token(user.id, auth_session.id, user.role)
        await self.session.commit()
        return IssuedTokens(user, access, expires_in, new_token, self._refresh_ttl_seconds())

    async def _active_user(self, user_id: uuid.UUID) -> User:
        user = await self.users.get(user_id)
        if not user or not user.is_active:
            raise Unauthorized("Session expired")
        return user

    async def logout(self, session_id: uuid.UUID) -> None:
        auth_session = await self.sessions.get(session_id)
        if auth_session and auth_session.revoked_at is None:
            auth_session.revoked_at = utcnow()
            await self.session.commit()

    async def authenticate(self, user_id: uuid.UUID, session_id: uuid.UUID) -> User:
        """Validate an access token's subject: the user must be active and the session not revoked."""
        auth_session = await self.sessions.get(session_id)
        if auth_session is None or auth_session.revoked_at is not None or auth_session.user_id != user_id:
            raise Unauthorized("Session expired")
        user = await self.users.get(user_id)
        if user is None or not user.is_active:
            raise Unauthorized("Session expired")
        return user

    async def _issue(self, user: User, client: Actor, user_agent: str | None) -> IssuedTokens:
        refresh = generate_token()
        auth_session = AuthSession(
            user_id=user.id,
            token_hash=hash_token(refresh),
            expires_at=utcnow() + timedelta(seconds=self._refresh_ttl_seconds()),
            ip_address=client.ip_address,
            user_agent=(user_agent or "")[:300],
        )
        self.sessions.add(auth_session)
        await self.session.flush()
        access, expires_in = create_access_token(user.id, auth_session.id, user.role)
        await self.session.commit()
        return IssuedTokens(user, access, expires_in, refresh, self._refresh_ttl_seconds())

    @staticmethod
    def _refresh_ttl_seconds() -> int:
        return get_settings().refresh_token_ttl_days * 86400

    # ---------- account ----------

    async def change_password(self, user: User, current: str, new: str, actor: Actor) -> None:
        if not verify_password(current, user.password_hash):
            raise ValidationFailed("Current password is incorrect")
        validate_password_strength(new, user.email)
        user.password_hash = hash_password(new)
        await self.sessions.revoke_all_for_user(user.id, utcnow())
        self.audit.record(actor, "user.password_changed", target_type="user", target_id=user.id)
        await self.session.commit()

    # ---------- user administration ----------

    async def list_users(self) -> list[User]:
        return await self.users.list()

    async def create_user(self, name: str, email: str, password: str, role: str, actor: Actor) -> User:
        if await self.users.by_email(email):
            raise Conflict("A user with this email already exists")
        validate_password_strength(password, email)
        user = User(name=name, email=email, password_hash=hash_password(password), role=role)
        self.users.add(user)
        await self.session.flush()
        self.audit.record(actor, "user.created", target_type="user", target_id=user.id, email=email, role=role)
        await self.session.commit()
        return user

    async def update_user(
        self, user_id: uuid.UUID, actor: Actor, *, name: str | None, role: str | None, is_active: bool | None
    ) -> User:
        user = await self._get(user_id)
        demoting = (role is not None and role != Role.ADMIN) or is_active is False
        if user.role == Role.ADMIN and user.is_active and demoting and await self.users.count_admins() <= 1:
            raise Conflict("The last active admin cannot be demoted or deactivated")
        if user.id == actor.user_id and demoting:
            raise Forbidden("You cannot remove your own admin access")
        if name is not None:
            user.name = name
        if role is not None:
            user.role = role
        if is_active is not None:
            user.is_active = is_active
            if not is_active:
                await self.sessions.revoke_all_for_user(user.id, utcnow())
        self.audit.record(actor, "user.updated", target_type="user", target_id=user.id, role=role, is_active=is_active)
        await self.session.commit()
        return user

    async def delete_user(self, user_id: uuid.UUID, actor: Actor) -> None:
        user = await self._get(user_id)
        if user.id == actor.user_id:
            raise Forbidden("You cannot delete your own account")
        if user.role == Role.ADMIN and user.is_active and await self.users.count_admins() <= 1:
            raise Conflict("The last admin cannot be deleted")
        await self.users.delete(user)
        self.audit.record(actor, "user.deleted", target_type="user", target_id=user_id, email=user.email)
        await self.session.commit()

    async def _get(self, user_id: uuid.UUID) -> User:
        user = await self.users.get(user_id)
        if user is None:
            raise NotFound("User")
        return user
