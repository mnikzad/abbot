import asyncio
import json
import sys
import types

import pytest

from services.browser.agent_browser import AgentBrowserService
from services.browser.playwright_browser import PlaywrightBrowserService
from services.web.base import EngineExecutionError, PageContent
from tools.job_scraper.handler import scrape_job_post
from tools.job_scraper.schemas import ScrapeRequest, ScrapeStatus
from tools.job_scraper.scrapers import BrowserJobScraper


class _FailingBrowser:
    name = "agent_browser"

    def __init__(self, exc: Exception):
        self._exc = exc

    def is_available(self) -> bool:
        return True

    async def fetch_page(
        self, url: str, *, wait_for_selector=None, min_chars=250, on_ready=None
    ) -> PageContent:
        raise self._exc


@pytest.mark.asyncio
async def test_browser_job_scraper_handles_engine_execution_error():
    scraper = BrowserJobScraper(
        engine=_FailingBrowser(EngineExecutionError("timed out", tool="agent_browser"))
    )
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


@pytest.mark.asyncio
async def test_browser_job_scraper_scrapes_with_agent_browser(monkeypatch, tmp_path):
    expanded = False
    url = "https://www.linkedin.com/jobs/view/42"

    class _FakeProc:
        def __init__(self, stdout: bytes, returncode: int = 0):
            self._stdout = stdout
            self.returncode = returncode

        async def communicate(self):
            return self._stdout, b""

        def kill(self):
            pass

        async def wait(self):
            return 0

    async def fake_exec(*cmd, **_kwargs):
        nonlocal expanded
        if "snapshot" in cmd:
            data = {"refs": {"e14": {"role": "button", "name": "See more"}}}
            return _FakeProc(json.dumps({"success": True, "data": data}).encode())
        if "click" in cmd and "@e14" in cmd:
            expanded = True
            return _FakeProc(b"{}")
        if "get" in cmd and "url" in cmd:
            return _FakeProc(json.dumps({"success": True, "data": {"url": url}}).encode())
        if "eval" in cmd:
            extra = ("Full backend architecture responsibilities. " * 8) if expanded else ""
            html = (
                "<html><head><meta name='company' content='Acme AI'></head>"
                f"<body><main><h1>Staff Python Engineer</h1><p>{extra}</p></main></body></html>"
            )
            return _FakeProc(json.dumps({"success": True, "data": {"result": html}}).encode())
        if "get" in cmd and "text" in cmd:
            return _FakeProc(json.dumps({"success": True, "data": {"text": ""}}).encode())
        return _FakeProc(b"{}")

    monkeypatch.setattr(
        "services.browser.agent_browser.resolve_agent_browser",
        lambda _bin=None: "/usr/bin/agent-browser",
    )
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    engine = AgentBrowserService(profile_dir=tmp_path / "prof", cdp_url="", wait_ms=0)
    res = await scrape_job_post(
        ScrapeRequest(job_id="j-ab", url=url, backend="agent_browser"),
        browser_engine=engine,
    )

    assert expanded is True
    assert res.status == ScrapeStatus.EXTRACTED
    assert res.job is not None
    assert res.job.title == "Staff Python Engineer"
    assert res.job.company == "Acme AI"
    assert "Full backend architecture responsibilities." in res.job.description
    assert res.job.raw_payload_patch.retrieval.tier == "agent_browser"
    assert res.job.raw_payload_patch.retrieval.backend == "agent_browser"


@pytest.mark.asyncio
async def test_browser_job_scraper_scrapes_with_playwright(monkeypatch, tmp_path):
    url = "https://www.linkedin.com/jobs/view/43"
    state = {"expanded": False, "closed": False}

    class _FakeLocator:
        def __init__(self, role: str):
            self._role = role

        async def count(self) -> int:
            return 1 if self._role == "button" else 0

        def nth(self, _idx: int):
            return self

        async def is_visible(self) -> bool:
            return self._role == "button"

        async def click(self, **_kwargs):
            state["expanded"] = True

    class _FakePage:
        url = "about:blank"

        async def goto(self, target: str, **_kwargs):
            self.url = target
            return types.SimpleNamespace(status=200)

        async def wait_for_function(self, _fn: str, **_kwargs):
            return None

        def get_by_role(self, role: str, name=None):
            return _FakeLocator(role)

        async def content(self) -> str:
            extra = ("Full distributed systems responsibilities. " * 8) if state["expanded"] else ""
            return (
                "<html><head><meta name='company' content='Beta Labs'></head>"
                f"<body><main><h1>Platform Engineer</h1><p>{extra}</p></main></body></html>"
            )

        async def inner_text(self, _sel: str) -> str:
            return ""

        async def close(self) -> None:
            state["closed"] = True

    class _FakeContext:
        async def route(self, _pattern: str, _handler):
            pass

        async def new_page(self) -> _FakePage:
            return _FakePage()

        async def close(self) -> None:
            pass

    class _FakeRuntime:
        chromium = types.SimpleNamespace(
            launch_persistent_context=lambda **_kwargs: asyncio.sleep(0, result=_FakeContext())
        )

        async def start(self):
            return self

        async def stop(self):
            pass

    mod = types.ModuleType("playwright.async_api")
    mod.async_playwright = lambda: _FakeRuntime()
    pkg = types.ModuleType("playwright")
    pkg.async_api = mod
    monkeypatch.setitem(sys.modules, "playwright", pkg)
    monkeypatch.setitem(sys.modules, "playwright.async_api", mod)
    monkeypatch.setattr("services.browser.playwright_browser.is_playwright_installed", lambda: True)

    engine = PlaywrightBrowserService(profile_dir=tmp_path / "prof", cdp_url="", wait_ms=0)
    res = await scrape_job_post(
        ScrapeRequest(job_id="j-pw", url=url, backend="playwright"),
        playwright_engine=engine,
    )
    await engine.close()

    assert state["expanded"] is True
    assert state["closed"] is True
    assert res.status == ScrapeStatus.EXTRACTED
    assert res.job is not None
    assert res.job.title == "Platform Engineer"
    assert res.job.company == "Beta Labs"
    assert "Full distributed systems responsibilities." in res.job.description
    assert res.job.raw_payload_patch.retrieval.tier == "playwright"
    assert res.job.raw_payload_patch.retrieval.backend == "playwright"
