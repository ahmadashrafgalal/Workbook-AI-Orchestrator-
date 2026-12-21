import uuid

import pytest
from pydantic import TypeAdapter, ValidationError

from workbook.core.errors import RateLimited
from workbook.core.ratelimit import MemoryRateLimiter
from workbook.core.schemas import Email
from workbook.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
    generate_token,
    hash_password,
    hash_token,
    verify_password,
)
from workbook.modules.identity.permissions import Permission, permissions_for
from workbook.modules.identity.service import validate_password_strength


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("correct horse 42")
    assert hashed.startswith("$argon2id$")
    assert verify_password("correct horse 42", hashed)
    assert not verify_password("wrong", hashed)
    assert not verify_password("anything", None)  # unknown user: same code path, always false


def test_access_token_roundtrip_and_tamper() -> None:
    user_id, session_id = uuid.uuid4(), uuid.uuid4()
    token, ttl = create_access_token(user_id, session_id, "editor")
    assert ttl == 15 * 60
    claims = decode_access_token(token)
    assert claims is not None
    assert (claims.user_id, claims.session_id, claims.role) == (user_id, session_id, "editor")
    head, body, sig = token.split(".")
    assert decode_access_token(f"{head}.{body}.{sig[:-2]}xx") is None
    assert decode_access_token("not-a-token") is None


def test_token_hash_is_keyed_and_stable() -> None:
    token = generate_token("wb-")
    assert token.startswith("wb-") and len(token) > 40
    assert hash_token(token) == hash_token(token)
    assert hash_token(token) != hash_token(token + "x")
    assert len(hash_token(token)) == 64


def test_secret_encryption() -> None:
    encrypted = encrypt_secret("sk-live-123")
    assert "sk-live-123" not in encrypted
    assert decrypt_secret(encrypted) == "sk-live-123"
    assert decrypt_secret(None) is None


@pytest.mark.parametrize(
    ("password", "ok"),
    [("short1", False), ("alllowercaseletters", False), ("Longer password 1", True), ("ahmad2024ahmad", False)],
)
def test_password_policy(password: str, ok: bool) -> None:
    if ok:
        validate_password_strength(password, "ahmad@workbook.local")
    else:
        with pytest.raises(Exception):  # noqa: B017
            validate_password_strength(password, "ahmad@workbook.local")


def test_email_validation() -> None:
    adapter = TypeAdapter(Email)
    assert adapter.validate_python(" Admin@Workbook.Local ") == "admin@workbook.local"
    for bad in ("no-at-sign", "a@b", "a b@c.com"):
        with pytest.raises(ValidationError):
            adapter.validate_python(bad)


def test_role_permissions() -> None:
    viewer, editor, admin = permissions_for("viewer"), permissions_for("editor"), permissions_for("admin")
    assert Permission.USE_AGENTS in viewer and Permission.MANAGE_AGENTS not in viewer
    assert Permission.MANAGE_KNOWLEDGE in editor and Permission.MANAGE_USERS not in editor
    assert Permission.MANAGE_PROVIDERS not in editor
    assert set(Permission) == set(admin)
    assert viewer < editor < admin


async def test_memory_rate_limiter() -> None:
    limiter = MemoryRateLimiter()
    for _ in range(3):
        await limiter.hit("k", 3, 60)
    with pytest.raises(RateLimited) as exc:
        await limiter.hit("k", 3, 60)
    assert exc.value.retry_after >= 1
    await limiter.reset("k")
    await limiter.hit("k", 3, 60)
