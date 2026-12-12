from __future__ import annotations

from core.config import settings
from core.exceptions import UnsupportedBackendError
from services.browser.base import BrowserEngine
from services.web.base import PageFetcher
from tools.job_scraper.schemas import ScrapeRequest, ScrapeResponse
from tools.job_scraper.scrapers import (
    BrowserJobScraper,
    FallbackJobScraper,
    HttpJobScraper,
    JobScraper,
)


def build_scrapers(
    *,
    http_fetcher: PageFetcher | None = None,
    browser_engine: BrowserEngine | None = None,
    playwright_engine: BrowserEngine | None = None,
) -> dict[str, JobScraper]:
    """Build the backend-name -> JobScraper strategy map."""
    http_scraper = HttpJobScraper(fetcher=http_fetcher)
    agent_browser_scraper = BrowserJobScraper(
        engine=browser_engine, engine_name="agent_browser"
    )
    playwright_scraper = BrowserJobScraper(
        engine=playwright_engine, engine_name="playwright"
    )
    scrapers: dict[str, JobScraper] = {
        "http": http_scraper,
        "agent_browser": agent_browser_scraper,
        "playwright": playwright_scraper,
    }
    default_browser = scrapers.get(
        settings.default_browser_backend, agent_browser_scraper
    )
    scrapers["auto"] = (
        FallbackJobScraper(primary=http_scraper, fallback=default_browser)
        if settings.render_enabled
        else http_scraper
    )
    return scrapers


async def scrape_job_post(
    request: ScrapeRequest,
    *,
    http_fetcher: PageFetcher | None = None,
    browser_engine: BrowserEngine | None = None,
    playwright_engine: BrowserEngine | None = None,
) -> ScrapeResponse:
    """Dispatch a scrape request to the requested JobScraper strategy."""
    scrapers = build_scrapers(
        http_fetcher=http_fetcher,
        browser_engine=browser_engine,
        playwright_engine=playwright_engine,
    )
    scraper = scrapers.get(request.backend)
    if scraper is None:
        raise UnsupportedBackendError(
            f"Unsupported backend: {request.backend}",
            tool="scraper",
            detail={"backend": request.backend, "supported": sorted(scrapers)},
        )
    return await scraper.scrape(request)
