import json
import logging

from fastapi import APIRouter
from fastapi.testclient import TestClient

from core.exceptions import (
    ExternalFetchError,
    UnsupportedBackendError,
)
from core.logging import JsonFormatter, _HealthCheckFilter, request_id_ctx
from main import app


def test_json_formatter_includes_request_id():
    formatter = JsonFormatter()
    token = request_id_ctx.set("req-123")
    try:
        record = logging.LogRecord(
            name="toolkit.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello %s",
            args=("world",),
            exc_info=None,
        )
        parsed = json.loads(formatter.format(record))
        assert parsed["level"] == "INFO"
        assert parsed["logger"] == "toolkit.test"
        assert parsed["message"] == "hello world"
        assert parsed["request_id"] == "req-123"
    finally:
        request_id_ctx.reset(token)


def test_health_check_filter_drops_health_access_logs():
    filt = _HealthCheckFilter()
    health_rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '127.0.0.1 - "GET /health HTTP/1.1" 200', (), None)
    scrape_rec = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '127.0.0.1 - "POST /tools/scraper/scrape HTTP/1.1" 200', (), None)
    assert filt.filter(health_rec) is False
    assert filt.filter(scrape_rec) is True


def test_request_id_header_propagated_and_generated(caplog):
    client = TestClient(app)

    with caplog.at_level(logging.INFO, logger="toolkit.request"):
        r1 = client.get("/health", headers={"X-Request-ID": "custom-trace-1"})
        assert r1.status_code == 200
        assert r1.headers["X-Request-ID"] == "custom-trace-1"

        r2 = client.get("/health")
        assert r2.status_code == 200
        assert len(r2.headers["X-Request-ID"]) > 10

    assert not [r for r in caplog.records if r.name == "toolkit.request"]


def test_validation_error_returns_uniform_envelope():
    client = TestClient(app)
    resp = client.post("/tools/scraper/scrape", json={"job_id": "1"})
    assert resp.status_code == 422
    body = resp.json()
    assert "error" in body
    assert body["error"]["type"] == "ValidationInputError"
    assert "url" in body["error"]["message"]
    assert isinstance(body["error"]["detail"], list)


def test_toolkit_error_and_unhandled_500_envelope():
    test_router = APIRouter()

    @test_router.get("/_test/unsupported")
    async def _unsupported():
        raise UnsupportedBackendError("bad backend", tool="scraper", detail="x")

    @test_router.get("/_test/external")
    async def _external():
        raise ExternalFetchError("upstream down", tool="scraper")

    @test_router.get("/_test/crash")
    async def _crash():
        raise RuntimeError("boom")

    app.include_router(test_router)
    client = TestClient(app, raise_server_exceptions=False)

    r1 = client.get("/_test/unsupported")
    assert r1.status_code == 422
    assert r1.json() == {
        "error": {
            "type": "UnsupportedBackendError",
            "message": "bad backend",
            "tool": "scraper",
            "detail": "x",
        }
    }

    r2 = client.get("/_test/external")
    assert r2.status_code == 502
    assert r2.json()["error"]["type"] == "ExternalFetchError"

    r3 = client.get("/_test/crash")
    assert r3.status_code == 500
    assert r3.json() == {
        "error": {
            "type": "InternalServerError",
            "message": "An unexpected error occurred.",
            "tool": None,
            "detail": None,
        }
    }
