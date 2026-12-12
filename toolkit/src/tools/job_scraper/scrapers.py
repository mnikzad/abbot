from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Literal

from core.config import settings
from core.exceptions import EngineUnavailableError
from services.browser.agent_browser import AgentBrowserService
from services.browser.base import BrowserEngine
from services.browser.playwright_browser import PlaywrightBrowserService
from services.browser.registry import browser_registry
from services.web.base import EngineExecutionError, PageContent, PageFetcher
from services.web.http_fetch import HttpFetchService
from tools.job_scraper.models import JobPage
from tools.job_scraper.parser import expand_collapsed_description
from tools.job_scraper.schemas import (
    RawPayloadPatch,
    RetrievalMetadata,
    ScrapedJob,
    ScrapeRequest,
    ScrapeResponse,
    ScrapeStatus,
)

logger = logging.getLogger("toolkit.tools.job_scraper.scrapers")

UNRENDERED_WARNING = "page looks unrendered (possible JS shell)"


class JobScraper(ABC):
    """Strategy interface for scraping a job posting into a ScrapeResponse."""

    @abstractmethod
    async def scrape(self, request: ScrapeRequest) -> ScrapeResponse:
        """Scrape the target job posting."""


class BaseJobScraper(JobScraper, ABC):
    """Shared template for single-backend scrapers that fetch PageContent."""

    tier: Literal["http", "agent_browser", "playwright"]

    @abstractmethod
    async def _fetch(self, request: ScrapeRequest) -> tuple[PageContent, str]:
        """Fetch raw PageContent and return (content, backend_name)."""

    async def scrape(self, request: ScrapeRequest) -> ScrapeResponse:
        content, backend_name = await self._fetch(request)
        return self._build_response(JobPage(content), backend_name=backend_name)

    def _build_response(self, page: JobPage, *, backend_name: str) -> ScrapeResponse:
        if page.error:
            return ScrapeResponse(
                status=ScrapeStatus.FAILED,
                reason="extraction_failed",
                error=page.error,
            )
        if page.status_code is None:
            return ScrapeResponse(
                status=ScrapeStatus.FAILED,
                reason="extraction_failed",
                error="No HTTP status code",
            )
        if page.is_not_found:
            return ScrapeResponse(
                status=ScrapeStatus.UNAVAILABLE,
                reason="not_found",
                error=f"HTTP {page.status_code}",
            )
        if page.needs_human_reason:
            error = f"HTTP {page.status_code}" if page.is_unauthorized else None
            return ScrapeResponse(
                status=ScrapeStatus.NEEDS_HUMAN,
                reason=page.needs_human_reason,
                error=error,
            )
        if page.is_http_error:
            return ScrapeResponse(
                status=ScrapeStatus.FAILED,
                reason="extraction_failed",
                error=f"HTTP {page.status_code}",
            )
        if page.is_expired:
            return ScrapeResponse(status=ScrapeStatus.UNAVAILABLE, reason="expired")
        if page.is_empty:
            return ScrapeResponse(
                status=ScrapeStatus.FAILED,
                reason="empty_content",
                error="No extractable job text found",
            )

        warnings = list(page.warnings)
        if page.is_unrendered:
            warnings.append(UNRENDERED_WARNING)

        return ScrapeResponse(
            status=ScrapeStatus.EXTRACTED,
            job=ScrapedJob(
                title=page.title,
                company=page.company,
                description=page.text,
                raw_payload_patch=RawPayloadPatch(
                    canonical_url=page.canonical_url,
                    apply_url=page.apply_url,
                    retrieval=RetrievalMetadata(
                        tier=self.tier,
                        backend=backend_name,
                        retrieved_at=datetime.now(UTC),
                        warnings=warnings,
                    ),
                ),
            ),
        )


class HttpJobScraper(BaseJobScraper):
    """Tier 1 scraper using direct HTTP fetch + HTML parsing."""

    tier = "http"

    def __init__(self, fetcher: PageFetcher | None = None) -> None:
        self._fetcher = fetcher or HttpFetchService()

    async def _fetch(self, request: ScrapeRequest) -> tuple[PageContent, str]:
        content = await self._fetcher.fetch(request.url)
        return content, "http"


class BrowserJobScraper(BaseJobScraper):
    """Tier 2 scraper using a rendered browser engine."""

    tier: Literal["http", "agent_browser", "playwright"] = "agent_browser"

    def __init__(
        self,
        engine: BrowserEngine | None = None,
        *,
        engine_name: Literal["agent_browser", "playwright"] = "agent_browser",
    ) -> None:
        self._engine = engine
        resolved_name = engine.name if engine is not None else engine_name
        self._engine_name: Literal["agent_browser", "playwright"] = (
            "playwright" if resolved_name == "playwright" else "agent_browser"
        )
        self.tier = self._engine_name

    def _resolve_engine(self) -> BrowserEngine:
        if self._engine is not None:
            return self._engine
        factory = (
            PlaywrightBrowserService
            if self._engine_name == "playwright"
            else AgentBrowserService
        )
        return browser_registry.get(self._engine_name) or browser_registry.register_if_absent(
            self._engine_name, factory
        )

    async def _fetch(self, request: ScrapeRequest) -> tuple[PageContent, str]:
        engine = self._resolve_engine()
        content = await engine.fetch_page(
            request.url,
            wait_for_selector=request.wait_for_selector,
            min_chars=settings.min_chars,
            on_ready=expand_collapsed_description,
        )
        return content, engine.name

    async def scrape(self, request: ScrapeRequest) -> ScrapeResponse:
        try:
            return await super().scrape(request)
        except (EngineUnavailableError, EngineExecutionError) as exc:
            logger.warning("Browser engine failed for %s: %s", request.url, exc.message)
            return ScrapeResponse(
                status=ScrapeStatus.FAILED,
                reason="extraction_failed",
                error=exc.message,
            )
        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}".strip(": ")
            logger.exception("Unexpected browser error for %s", request.url)
            return ScrapeResponse(
                status=ScrapeStatus.FAILED,
                reason="extraction_failed",
                error=msg,
            )


class FallbackJobScraper(JobScraper):
    """Decorator that runs a primary scraper and escalates to a fallback when needed."""

    def __init__(self, primary: JobScraper, fallback: JobScraper) -> None:
        self._primary = primary
        self._fallback = fallback

    async def scrape(self, request: ScrapeRequest) -> ScrapeResponse:
        first = await self._primary.scrape(request)
        if not self._should_escalate(first):
            return first

        logger.info("Escalating job_id=%s url=%s to fallback scraper", request.job_id, request.url)
        second = await self._fallback.scrape(request)
        return self._choose_better(first, second)

    @staticmethod
    def _should_escalate(response: ScrapeResponse) -> bool:
        if response.status == ScrapeStatus.UNAVAILABLE:
            return False
        if response.status == ScrapeStatus.EXTRACTED:
            return (
                response.job is not None
                and UNRENDERED_WARNING in response.job.raw_payload_patch.retrieval.warnings
            )
        return True

    @staticmethod
    def _choose_better(first: ScrapeResponse, second: ScrapeResponse) -> ScrapeResponse:
        second_ok = second.status == ScrapeStatus.EXTRACTED and second.job is not None
        first_ok = first.status == ScrapeStatus.EXTRACTED and first.job is not None

        if second_ok:
            assert second.job is not None
            if first_ok and first.job is not None and len(second.job.description) <= len(first.job.description):
                first.job.raw_payload_patch.retrieval.warnings.append(
                    "rendered page had no more text than Tier 1 HTTP fetch; kept Tier 1 output"
                )
                return first
            return second

        if first_ok:
            assert first.job is not None
            first.job.raw_payload_patch.retrieval.warnings.append(
                "Tier 2 browser render did not produce usable content; kept Tier 1 output"
            )
            return first

        if first.status == ScrapeStatus.NEEDS_HUMAN and second.status == ScrapeStatus.FAILED:
            return first
        return second if (second.error or second.reason != "extraction_failed") else first
