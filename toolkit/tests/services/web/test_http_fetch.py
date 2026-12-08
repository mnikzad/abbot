import httpx
import pytest

from services.web.http_fetch import HttpFetchService


@pytest.mark.asyncio
async def test_http_fetch_success(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html><body><main>Hello Job</main></body></html>")

    transport = httpx.MockTransport(handler)
    orig_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)

    service = HttpFetchService(timeout_seconds=5.0)
    res = await service.fetch("https://example.com/jobs/1")
    assert res.status_code == 200
    assert res.error is None
    assert "Hello Job" in (res.html or "")


@pytest.mark.asyncio
async def test_http_fetch_handles_network_error(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    transport = httpx.MockTransport(handler)
    orig_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = transport
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", mock_client)

    service = HttpFetchService(timeout_seconds=5.0)
    res = await service.fetch("https://example.com/jobs/1")
    assert res.status_code is None
    assert res.error is not None
    assert "ConnectError" in res.error
