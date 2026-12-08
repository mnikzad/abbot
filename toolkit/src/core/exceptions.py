import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("toolkit.errors")


class ToolkitError(Exception):
    """Base class for all handled toolkit application errors."""

    status_code = 500

    def __init__(
        self,
        message: str,
        *,
        tool: str | None = None,
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.tool = tool
        self.detail = detail


class ValidationInputError(ToolkitError):
    """Raised when input parameters fail semantic validation."""

    status_code = 422


class UnsupportedBackendError(ValidationInputError):
    """Raised when a caller requests an unknown or unsupported backend."""

    status_code = 422


class ToolExecutionError(ToolkitError):
    """Raised when a tool fails unexpectedly during execution."""

    status_code = 500


class ExternalFetchError(ToolExecutionError):
    """Raised when an upstream HTTP or browser fetch fails at the transport level."""

    status_code = 502


class EngineUnavailableError(ToolExecutionError):
    """Raised when a required execution engine (e.g. agent-browser) is unavailable."""

    status_code = 503


def _error_response(exc: ToolkitError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "type": type(exc).__name__,
                "message": exc.message,
                "tool": exc.tool,
                "detail": exc.detail,
            }
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register uniform JSON error envelope handlers on the FastAPI app."""

    @app.exception_handler(ToolkitError)
    async def handle_toolkit_error(request: Request, exc: ToolkitError):
        if exc.status_code >= 500:
            logger.exception("Unhandled tool error", exc_info=exc)
        else:
            logger.warning("Request rejected: %s", exc.message)
        return _error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation_error(
        request: Request, exc: RequestValidationError
    ):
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
                    "tool": None,
                    "detail": problems,
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):
        logger.exception("Unexpected error", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "type": "InternalServerError",
                    "message": "An unexpected error occurred.",
                    "tool": None,
                    "detail": None,
                }
            },
        )
