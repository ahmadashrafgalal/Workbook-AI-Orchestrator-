"""Public API CORS is scoped to /v1 and never allows credentials."""

import httpx
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from workbook.core.middleware import PublicApiCorsMiddleware


def _app(origins: list[str]) -> PublicApiCorsMiddleware:
    async def ok(_request):
        return PlainTextResponse("ok")

    inner = Starlette(routes=[Route("/v1/chat", ok, methods=["POST"]), Route("/api/me", ok)])
    return PublicApiCorsMiddleware(inner, origins=origins)


async def _client(origins: list[str]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(origins)), base_url="http://test")


PREFLIGHT = {"access-control-request-method": "POST", "access-control-request-headers": "authorization,content-type"}


async def test_preflight_allowed_origin() -> None:
    async with await _client(["https://portal.example.com"]) as c:
        r = await c.options("/v1/chat", headers={"origin": "https://portal.example.com", **PREFLIGHT})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "https://portal.example.com"
    assert "authorization" in r.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in r.headers


async def test_preflight_unknown_origin_rejected() -> None:
    async with await _client(["https://portal.example.com"]) as c:
        r = await c.options("/v1/chat", headers={"origin": "https://evil.example.com", **PREFLIGHT})
    assert r.status_code == 400
    assert "access-control-allow-origin" not in r.headers


async def test_simple_request_gets_header_and_wildcard_covers_file_pages() -> None:
    async with await _client(["*"]) as c:
        r = await c.post("/v1/chat", headers={"origin": "null"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "*"


async def test_console_api_never_gets_cors() -> None:
    async with await _client(["*"]) as c:
        r = await c.get("/api/me", headers={"origin": "https://portal.example.com"})
        pre = await c.options("/api/me", headers={"origin": "https://portal.example.com", **PREFLIGHT})
    assert "access-control-allow-origin" not in r.headers
    assert "access-control-allow-origin" not in pre.headers
