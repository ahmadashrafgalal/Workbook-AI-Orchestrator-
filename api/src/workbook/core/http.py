"""HTTP helpers shared by routers: client identity, SSE framing, error mapping."""

import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.exceptions import HTTPException as StarletteHTTPException

from workbook.core.db import get_session
from workbook.core.errors import AppError, RateLimited

log = logging.getLogger(__name__)

DbSession = Annotated[AsyncSession, Depends(get_session)]


def client_ip(request: Request) -> str | None:
    """Client address. nginx sets X-Real-IP; uvicorn's proxy-headers handles X-Forwarded-For."""
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip[:64]
    return request.client.host if request.client else None


# ---------- server-sent events ----------

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"


def sse_response(events: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(events, media_type="text/event-stream", headers=SSE_HEADERS)


# ---------- error mapping ----------


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {"Retry-After": str(exc.retry_after)} if isinstance(exc, RateLimited) else None
        return JSONResponse({"detail": exc.detail, "code": exc.code}, status_code=exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        messages = []
        for err in exc.errors():
            field = ".".join(str(p) for p in err.get("loc", []) if p not in {"body", "query", "path"})
            msg = str(err.get("msg", "Invalid value")).removeprefix("Value error, ")
            messages.append(f"{field}: {msg}" if field else msg)
        return JSONResponse(
            {"detail": "; ".join(messages) or "Invalid request", "code": "validation_error"}, status_code=422
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse({"detail": str(exc.detail), "code": "http_error"}, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        # Never leak internals to clients; the request id ties the log entry to the response.
        log.exception("Unhandled error")
        return JSONResponse({"detail": "Internal server error", "code": "internal_error"}, status_code=500)
