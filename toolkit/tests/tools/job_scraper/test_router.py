from fastapi.testclient import TestClient

from main import app
from tools.job_scraper.schemas import ScrapeResponse, ScrapeStatus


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
            "backend": "playwright",
        },
    )
    assert resp.status_code == 422
    data = resp.json()
    assert data["error"]["type"] == "UnsupportedBackendError"
    assert data["error"]["tool"] == "scraper"
