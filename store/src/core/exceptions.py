import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("store.errors")


class StoreError(Exception):
    """Base class for handled store service errors."""

    status_code = 500

    def __init__(self, message: str, *, detail: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.detail = detail


class NotFoundError(StoreError):
    """Raised when a requested job or active profile does not exist."""

    status_code = 404


class ConflictError(StoreError):
    """Raised when a write conflicts with current persisted state."""

    status_code = 409


class ValidationInputError(StoreError):
    """Raised when request input fails domain validation."""

    status_code = 422


class DatabaseUnavailableError(StoreError):
    """Raised when the Postgres database cannot be reached."""

    status_code = 503


def _error_response(exc: StoreError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "type": type(exc).__name__,
                "message": exc.message,
                "detail": exc.detail,
            }
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register uniform JSON error envelope handlers on the FastAPI app."""

    @app.exception_handler(StoreError)
    async def handle_store_error(request: Request, exc: StoreError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.exception("Unhandled service error", exc_info=exc)
        else:
            logger.warning("Request rejected: %s", exc.message)
        return _error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        problems: list[str] = []
        for err in exc.errors():
            location = ".".join(str(p) for p in err.get("loc", ()) if p != "body")
            message = err.get("msg", "invalid value")
            problems.append(f"{location}: {message}" if location else message)

        logger.warning(
            "Request rejected: %s", "; ".join(problems) or "invalid request body"
        )
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "type": "ValidationInputError",
                    "message": "; ".join(problems) or "The request body is not valid.",
                    "detail": problems,
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unexpected error", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "type": "InternalServerError",
                    "message": "An unexpected error occurred.",
                    "detail": None,
                }
            },
        )
