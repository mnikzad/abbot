import asyncio

import pytest
from fastapi.testclient import TestClient

from main import app
from tools.job_scraper.router import scrape_endpoint
from tools.job_scraper.schemas import ScrapeRequest, ScrapeResponse, ScrapeStatus


def test_scrape_endpoint_returns_extracted_payload(monkeypatch):
    async def fake_scrape(req):
        return ScrapeResponse(
            status=ScrapeStatus.EXTRACTED,
            reason=None,
            job={
                "title": "Senior Go Engineer",
                "company": "Acme",
                "description": "Build Go microservices.",
                "raw_payload_patch": {
                    "canonical_url": req.url,
                    "apply_url": f"{req.url}/apply",
                    "retrieval": {
                        "tier": "http",
                        "backend": "http",
                        "retrieved_at": "2026-12-08T10:00:00Z",
                        "warnings": [],
                    },
                },
            },
            error=None,
        )

    monkeypatch.setattr("tools.job_scraper.router.scrape_job_post", fake_scrape)

    client = TestClient(app)
    resp = client.post(
        "/tools/scraper/scrape",
        json={"job_id": "job-42", "url": "https://example.com/jobs/42"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "extracted"
    assert data["job"]["title"] == "Senior Go Engineer"


def test_scrape_endpoint_unsupported_backend_returns_422_envelope():
    client = TestClient(app)
    resp = client.post(
        "/tools/scraper/scrape",
        json={
            "job_id": "job-42",
            "url": "https://example.com/jobs/42",
            "backend": "nonexistent",
        },
    )
    assert resp.status_code == 422
    data = resp.json()
    assert data["error"]["type"] == "UnsupportedBackendError"
    assert data["error"]["tool"] == "scraper"


@pytest.mark.asyncio
async def test_scrape_endpoint_cancels_on_client_disconnect(monkeypatch):
    cancelled = False
    started = asyncio.Event()
    disconnected = False

    async def fake_scrape(_req):
        nonlocal cancelled
        started.set()
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            cancelled = True
            raise

    class _FakeRequest:
        async def is_disconnected(self) -> bool:
            return disconnected

    monkeypatch.setattr("tools.job_scraper.router.scrape_job_post", fake_scrape)
    monkeypatch.setattr("tools.job_scraper.router._DISCONNECT_POLL_SECONDS", 0.01)

    req = ScrapeRequest(job_id="job-99", url="https://example.com/jobs/99")
    task = asyncio.create_task(scrape_endpoint(_FakeRequest(), req))
    await started.wait()
    disconnected = True
    resp = await task
    assert resp.status_code == 499
    assert cancelled is True
