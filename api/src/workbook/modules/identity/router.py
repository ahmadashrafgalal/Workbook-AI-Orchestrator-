import uuid
from typing import Annotated

from fastapi import APIRouter, Request, Response, status

from workbook.core.config import get_settings
from workbook.core.errors import Unauthorized
from workbook.core.http import DbSession
from workbook.modules.identity.deps import CurrentPrincipal, Principal, client_actor, require
from workbook.modules.identity.permissions import Permission, permissions_for
from workbook.modules.identity.schemas import (
    LoginIn,
    MeOut,
    PasswordChangeIn,
    SetupIn,
    TokenOut,
    UserCreateIn,
    UserOut,
    UserUpdateIn,
)
from workbook.modules.identity.service import IdentityService, IssuedTokens

router = APIRouter(prefix="/api", tags=["identity"])

REFRESH_COOKIE = "wb_refresh"
REFRESH_COOKIE_PATH = "/api/auth"


def me_out(user) -> MeOut:
    return MeOut.model_validate(
        {**UserOut.model_validate(user).model_dump(), "permissions": sorted(permissions_for(user.role))}
    )


def _secure_cookie(request: Request) -> bool:
    mode = get_settings().cookie_secure
    if mode == "auto":
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme
        return proto == "https"
    return mode == "true"


def _token_response(request: Request, response: Response, issued: IssuedTokens) -> TokenOut:
    # The refresh token never reaches JavaScript: httpOnly, same-site, scoped to the auth endpoints.
    if issued.refresh_token is not None:
        response.set_cookie(
            REFRESH_COOKIE,
            issued.refresh_token,
            max_age=issued.refresh_expires_in,
            path=REFRESH_COOKIE_PATH,
            httponly=True,
            secure=_secure_cookie(request),
            samesite="strict",
        )
    response.headers["Cache-Control"] = "no-store"
    return TokenOut(access_token=issued.access_token, expires_in=issued.expires_in, user=me_out(issued.user))


@router.get("/setup")
async def setup_status(session: DbSession) -> dict:
    return {"setup_done": await IdentityService(session).is_setup_done()}


@router.post("/setup")
async def setup(body: SetupIn, request: Request, response: Response, session: DbSession) -> TokenOut:
    issued = await IdentityService(session).setup(
        body.name, body.email, body.password, client_actor(request), request.headers.get("user-agent")
    )
    return _token_response(request, response, issued)


@router.post("/auth/login")
async def login(body: LoginIn, request: Request, response: Response, session: DbSession) -> TokenOut:
    issued = await IdentityService(session).login(
        body.email, body.password, client_actor(request), request.headers.get("user-agent")
    )
    return _token_response(request, response, issued)


@router.post("/auth/refresh")
async def refresh(request: Request, response: Response, session: DbSession) -> TokenOut:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise Unauthorized("Not authenticated")
    try:
        issued = await IdentityService(session).refresh(token, client_actor(request))
    except Unauthorized:
        response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
        raise
    return _token_response(request, response, issued)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(principal: CurrentPrincipal, session: DbSession) -> Response:
    await IdentityService(session).logout(principal.session_id)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
    return response


@router.get("/auth/me")
async def me(principal: CurrentPrincipal) -> MeOut:
    return me_out(principal.user)


@router.post("/auth/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(body: PasswordChangeIn, principal: CurrentPrincipal, session: DbSession) -> Response:
    await IdentityService(session).change_password(
        principal.user, body.current_password, body.new_password, principal.actor
    )
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
    return response


# ---------- users ----------

ManageUsers = Annotated[Principal, require(Permission.MANAGE_USERS)]


@router.get("/users")
async def list_users(_: ManageUsers, session: DbSession) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in await IdentityService(session).list_users()]


@router.post("/users", status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreateIn, principal: ManageUsers, session: DbSession) -> UserOut:
    user = await IdentityService(session).create_user(body.name, body.email, body.password, body.role, principal.actor)
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}")
async def update_user(user_id: uuid.UUID, body: UserUpdateIn, principal: ManageUsers, session: DbSession) -> UserOut:
    user = await IdentityService(session).update_user(
        user_id, principal.actor, name=body.name, role=body.role, is_active=body.is_active
    )
    return UserOut.model_validate(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(user_id: uuid.UUID, principal: ManageUsers, session: DbSession) -> Response:
    await IdentityService(session).delete_user(user_id, principal.actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
