import pytest

from core.exceptions import EngineUnavailableError, UnsupportedBackendError
from services.web.base import PageContent
from tools.job_scraper.handler import scrape_job_post
from tools.job_scraper.schemas import ScrapeRequest, ScrapeStatus


class _FakeFetcher:
    name = "http"

    def __init__(self, response: PageContent):
        self.response = response
        self.called = False

    async def fetch(self, url: str) -> PageContent:
        self.called = True
        return self.response


class _FakeBrowser:
    def __init__(
        self,
        response: PageContent | None = None,
        exc: Exception | None = None,
        *,
        name: str = "playwright",
    ):
        self.name = name
        self.response = response
        self.exc = exc
        self.called = False

    def is_available(self) -> bool:
        return True

    async def fetch_page(
        self, url: str, *, wait_for_selector=None, min_chars=250, on_ready=None
    ) -> PageContent:
        self.called = True
        if self.exc:
            raise self.exc
        assert self.response is not None
        return self.response


@pytest.mark.asyncio
async def test_tier1_static_job_skips_browser():
    long_desc = "Build distributed systems in Python and PostgreSQL. " * 10
    fetcher = _FakeFetcher(
        PageContent(
            url="https://example.com/job",
            final_url="https://example.com/job",
            status_code=200,
            html=f"<html><body><main><h1>Backend Engineer</h1><p>{long_desc}</p></main></body></html>",
        )
    )
    browser = _FakeBrowser()

    res = await scrape_job_post(
        ScrapeRequest(job_id="j1", url="https://example.com/job"),
        http_fetcher=fetcher,
        browser_engine=browser,
    )
    assert res.status == ScrapeStatus.EXTRACTED
    assert res.job is not None
    assert res.job.title == "Backend Engineer"
    assert res.job.raw_payload_patch.retrieval.tier == "http"
    assert fetcher.called is True
    assert browser.called is False


@pytest.mark.asyncio
async def test_spa_shell_escalates_to_tier2():
    fetcher = _FakeFetcher(
        PageContent(
            url="https://example.com/spa",
            final_url="https://example.com/spa",
            status_code=200,
            html='<html><body><div id="root"></div></body></html>',
        )
    )
    rendered_text = "Full rendered job description for Platform Engineer. " * 10
    browser = _FakeBrowser(
        PageContent(
            url="https://example.com/spa",
            final_url="https://example.com/spa",
            status_code=200,
            html=f"<html><body><main><h1>Platform Engineer</h1><p>{rendered_text}</p></main></body></html>",
            text=rendered_text,
        )
    )

    res = await scrape_job_post(
        ScrapeRequest(job_id="j2", url="https://example.com/spa"),
        http_fetcher=fetcher,
        playwright_engine=browser,
    )
    assert res.status == ScrapeStatus.EXTRACTED
    assert res.job is not None
    assert res.job.raw_payload_patch.retrieval.tier == "playwright"
    assert browser.called is True


@pytest.mark.asyncio
async def test_backend_pinning_http_never_escalates_and_unknown_raises():
    fetcher = _FakeFetcher(
        PageContent(
            url="https://example.com/spa",
            final_url="https://example.com/spa",
            status_code=200,
            html='<html><body><div id="root"></div></body></html>',
        )
    )
    browser = _FakeBrowser()

    res = await scrape_job_post(
        ScrapeRequest(job_id="j3", url="https://example.com/spa", backend="http"),
        http_fetcher=fetcher,
        browser_engine=browser,
    )
    assert res.status == ScrapeStatus.FAILED
    assert browser.called is False

    with pytest.raises(UnsupportedBackendError):
        await scrape_job_post(
            ScrapeRequest(job_id="j4", url="https://example.com/spa", backend="unknown"),
            http_fetcher=fetcher,
            browser_engine=browser,
        )


@pytest.mark.asyncio
async def test_backend_agent_browser_skips_tier1():
    fetcher = _FakeFetcher(
        PageContent(
            url="https://example.com/job",
            final_url="https://example.com/job",
            status_code=200,
            html="<html><body>Should not be called</body></html>",
        )
    )
    rendered_text = "Detailed browser job description with requirements and benefits. " * 10
    browser = _FakeBrowser(
        PageContent(
            url="https://example.com/job",
            final_url="https://example.com/job",
            status_code=200,
            text=rendered_text,
        ),
        name="agent_browser",
    )

    res = await scrape_job_post(
        ScrapeRequest(job_id="j5", url="https://example.com/job", backend="agent_browser"),
        http_fetcher=fetcher,
        browser_engine=browser,
    )
    assert res.status == ScrapeStatus.EXTRACTED
    assert res.job is not None
    assert res.job.raw_payload_patch.retrieval.tier == "agent_browser"
    assert fetcher.called is False
    assert browser.called is True


@pytest.mark.asyncio
async def test_never_downgrade_on_auto_escalation_with_short_usable_tier1():
    usable_tier1 = "Python Engineer working on APIs and distributed systems in Berlin. " * 3
    fetcher = _FakeFetcher(
        PageContent(
            url="https://example.com/job",
            final_url="https://example.com/job",
            status_code=200,
            html=f'<html><body><div id="root"></div><main><p>{usable_tier1}</p></main></body></html>',
        )
    )
    browser = _FakeBrowser(
        PageContent(
            url="https://example.com/job",
            final_url="https://example.com/job",
            status_code=200,
            text="Short",
        )
    )

    res = await scrape_job_post(
        ScrapeRequest(job_id="j5b", url="https://example.com/job"),
        http_fetcher=fetcher,
        playwright_engine=browser,
    )
    assert res.status == ScrapeStatus.EXTRACTED
    assert res.job is not None
    assert res.job.raw_payload_patch.retrieval.tier == "http"
    assert any("kept Tier 1" in w for w in res.job.raw_payload_patch.retrieval.warnings)


@pytest.mark.asyncio
async def test_needs_human_and_404_unavailable():
    fetcher_auth = _FakeFetcher(
        PageContent(
            url="https://linkedin.com/jobs/view/1",
            final_url="https://linkedin.com/uas/login",
            status_code=200,
            html="<html><body>Sign in to view</body></html>",
        )
    )
    browser_unavailable = _FakeBrowser(exc=EngineUnavailableError("not installed"))

    r_auth = await scrape_job_post(
        ScrapeRequest(job_id="j6", url="https://linkedin.com/jobs/view/1"),
        http_fetcher=fetcher_auth,
        playwright_engine=browser_unavailable,
    )
    assert r_auth.status == ScrapeStatus.NEEDS_HUMAN
    assert r_auth.reason == "login_required"
    assert r_auth.job is None

    fetcher_404 = _FakeFetcher(
        PageContent(
            url="https://example.com/gone",
            final_url="https://example.com/gone",
            status_code=404,
            html="Not Found",
        )
    )
    r_404 = await scrape_job_post(
        ScrapeRequest(job_id="j7", url="https://example.com/gone"),
        http_fetcher=fetcher_404,
        playwright_engine=browser_unavailable,
    )
    assert r_404.status == ScrapeStatus.UNAVAILABLE
    assert r_404.reason == "not_found"


@pytest.mark.asyncio
async def test_backend_playwright_skips_tier1():
    fetcher = _FakeFetcher(
        PageContent(
            url="https://example.com/job",
            final_url="https://example.com/job",
            status_code=200,
            html="<html><body>Should not be called</body></html>",
        )
    )
    rendered_text = "Detailed Playwright job description with requirements and benefits. " * 10
    pw_browser = _FakeBrowser(
        PageContent(
            url="https://example.com/job",
            final_url="https://example.com/job",
            status_code=200,
            text=rendered_text,
        )
    )
    pw_browser.name = "playwright"

    res = await scrape_job_post(
        ScrapeRequest(job_id="j8", url="https://example.com/job", backend="playwright"),
        http_fetcher=fetcher,
        playwright_engine=pw_browser,
    )
    assert res.status == ScrapeStatus.EXTRACTED
    assert res.job is not None
    assert res.job.raw_payload_patch.retrieval.tier == "playwright"
    assert res.job.raw_payload_patch.retrieval.backend == "playwright"
    assert fetcher.called is False
    assert pw_browser.called is True
