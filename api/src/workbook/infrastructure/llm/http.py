"""One pooled HTTP client per process for all provider traffic."""

import httpx

_client: httpx.AsyncClient | None = None

TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=60.0, pool=30.0)
LIMITS = httpx.Limits(max_connections=200, max_keepalive_connections=40)


def get_http_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=TIMEOUT, limits=LIMITS, follow_redirects=False)
    return _client


async def close_http_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
    _client = None
