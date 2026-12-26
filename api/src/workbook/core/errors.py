"""Domain errors. Services raise these; the API layer maps them to HTTP responses.

Every error response has the shape {"detail": str, "code": str} so clients can
show `detail` and branch on `code`.
"""

from http import HTTPStatus


class AppError(Exception):
    status: int = HTTPStatus.BAD_REQUEST
    code: str = "bad_request"

    def __init__(self, detail: str | None = None) -> None:
        super().__init__(detail or self.default_detail())
        self.detail = detail or self.default_detail()

    @classmethod
    def default_detail(cls) -> str:
        return HTTPStatus(cls.status).phrase


class NotFound(AppError):
    status = HTTPStatus.NOT_FOUND
    code = "not_found"

    def __init__(self, what: str = "Resource") -> None:
        super().__init__(f"{what} not found")


class Conflict(AppError):
    status = HTTPStatus.CONFLICT
    code = "conflict"


class ValidationFailed(AppError):
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    code = "validation_error"


class ReadingModelMissing(Conflict):
    """The document project has no OCR model to read text with."""

    code = "no_reading_model"

    def __init__(self) -> None:
        super().__init__("No reading model is linked to this project yet. Link one in the project's settings.")


class Unauthorized(AppError):
    status = HTTPStatus.UNAUTHORIZED
    code = "unauthorized"


class Forbidden(AppError):
    status = HTTPStatus.FORBIDDEN
    code = "forbidden"


class RateLimited(AppError):
    status = HTTPStatus.TOO_MANY_REQUESTS
    code = "rate_limited"

    def __init__(self, retry_after: int) -> None:
        super().__init__("Too many requests. Please try again later.")
        self.retry_after = retry_after


class PayloadTooLarge(AppError):
    status = HTTPStatus.REQUEST_ENTITY_TOO_LARGE
    code = "payload_too_large"


class UpstreamError(AppError):
    """A model provider (OpenAI, Ollama, …) failed or is unreachable."""

    status = HTTPStatus.BAD_GATEWAY
    code = "upstream_error"
