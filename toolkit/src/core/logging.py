import contextvars
import json
import logging
import sys
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware

from core.config import settings

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar(
    "request_id", default="-"
)


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON with request_id context."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_ctx.get(),
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload)


class _HealthCheckFilter(logging.Filter):
    """Drop /health access log records so periodic probes don't flood logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        return " /health " not in record.getMessage()


def configure_logging() -> None:
    """Configure root logger to emit structured JSON lines to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(settings.log_level.upper())

    logging.getLogger("uvicorn.access").addFilter(_HealthCheckFilter())


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Propagate or generate X-Request-ID and emit structured request logs."""

    async def dispatch(self, request, call_next):
        incoming = request.headers.get(settings.request_id_header)
        request_id = incoming or str(uuid.uuid4())
        token = request_id_ctx.set(request_id)
        start = time.monotonic()
        try:
            response = await call_next(request)
            duration_ms = (time.monotonic() - start) * 1000
            response.headers[settings.request_id_header] = request_id
            if request.url.path != "/health":
                logging.getLogger("toolkit.request").info(
                    "%s %s -> %s (%.1fms)",
                    request.method,
                    request.url.path,
                    response.status_code,
                    duration_ms,
                )
            return response
        finally:
            request_id_ctx.reset(token)
