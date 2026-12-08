import pytest

from services.web.base import EngineExecutionError, PageContent
from tools.job_scraper.schemas import ScrapeRequest, ScrapeStatus
from tools.job_scraper.scrapers import BrowserJobScraper


class _FailingBrowser:
    name = "agent_browser"

    def __init__(self, exc: Exception):
        self._exc = exc

    def is_available(self) -> bool:
        return True

    async def fetch_page(self, url: str, *, wait_for_selector=None, min_chars=250) -> PageContent:
        raise self._exc


@pytest.mark.asyncio
async def test_browser_job_scraper_handles_engine_execution_error():
    scraper = BrowserJobScraper(engine=_FailingBrowser(EngineExecutionError("timed out", tool="agent_browser")))
    res = await scraper.scrape(ScrapeRequest(job_id="j1", url="https://example.com/job"))
    assert res.status == ScrapeStatus.FAILED
    assert res.reason == "extraction_failed"
    assert res.error == "timed out"


@pytest.mark.asyncio
async def test_browser_job_scraper_handles_unexpected_exception():
    scraper = BrowserJobScraper(engine=_FailingBrowser(RuntimeError("unexpected boom")))
    res = await scraper.scrape(ScrapeRequest(job_id="j2", url="https://example.com/job"))
    assert res.status == ScrapeStatus.FAILED
    assert res.reason == "extraction_failed"
    assert "RuntimeError: unexpected boom" in (res.error or "")
