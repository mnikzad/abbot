import asyncio
import re
import sys
import types

import pytest

from services.browser.playwright_browser import (
    PlaywrightBrowserService,
    _abort_heavy_assets,
    is_playwright_installed,
)
from services.web.base import EngineExecutionError, EngineUnavailableError


class _FakeResponse:
    def __init__(self, status: int = 200):
        self.status = status


class _FakeLocator:
    def __init__(self, visible: bool = False, on_click=None):
        self._visible = visible
        self._on_click = on_click

    async def count(self) -> int:
        return 1 if self._on_click is not None else 0

    def nth(self, _idx: int):
        return self

    async def is_visible(self) -> bool:
        return self._visible

    async def click(self, **_kwargs):
        if self._on_click:
            self._on_click()


class _FakePage:
    def __init__(self, *, on_goto=None, expandable: bool = False):
        self._on_goto = on_goto
        self._expandable = expandable
        self.expanded = False
        self.url = "about:blank"
        self.closed = False

    async def goto(self, url: str, **_kwargs):
        self.url = url
        if self._on_goto:
            await self._on_goto(url)
        return _FakeResponse(status=200)

    async def wait_for_function(self, _fn: str, **_kwargs):
        return None

    async def wait_for_selector(self, _sel: str, **_kwargs):
        return None

    def get_by_role(self, role: str, name=None):
        if self._expandable and role == "button":
            return _FakeLocator(visible=True, on_click=lambda: setattr(self, "expanded", True))
        return _FakeLocator(visible=False)

    async def content(self) -> str:
        tail = " Expanded details." if self.expanded else ""
        return f"<html><body><h1>Role</h1><p>{'Full job details. ' * 20}{tail}</p></body></html>"

    async def inner_text(self, _selector: str) -> str:
        return ""

    async def close(self) -> None:
        self.closed = True


class _FakeContext:
    def __init__(self, *, on_goto=None, expandable: bool = False):
        self.pages: list[_FakePage] = []
        self.routes = []
        self.closed = False
        self._on_goto = on_goto
        self._expandable = expandable

    async def route(self, pattern: str, handler):
        self.routes.append((pattern, handler))

    async def new_page(self) -> _FakePage:
        page = _FakePage(on_goto=self._on_goto, expandable=self._expandable)
        self.pages.append(page)
        return page

    async def close(self) -> None:
        self.closed = True


class _FakePlaywrightRuntime:
    def __init__(self, contexts_created: list[_FakeContext], context_factory):
        self._contexts_created = contexts_created
        self._context_factory = context_factory
        self.stopped = False

        class _Chromium:
            async def launch_persistent_context(inner_self, **_kwargs):
                ctx = self._context_factory()
                self._contexts_created.append(ctx)
                return ctx

        self.chromium = _Chromium()

    async def start(self):
        return self

    async def stop(self) -> None:
        self.stopped = True


def _install_fake_playwright(monkeypatch, runtime):
    mod = types.ModuleType("playwright.async_api")
    mod.async_playwright = lambda: runtime
    pkg = types.ModuleType("playwright")
    pkg.async_api = mod
    monkeypatch.setitem(sys.modules, "playwright", pkg)
    monkeypatch.setitem(sys.modules, "playwright.async_api", mod)
    monkeypatch.setattr("services.browser.playwright_browser.is_playwright_installed", lambda: True)


@pytest.mark.asyncio
async def test_playwright_runs_concurrent_tabs_and_reuses_warm_context(monkeypatch, tmp_path):
    contexts: list[_FakeContext] = []
    in_flight = 0
    max_observed = 0
    both_entered = asyncio.Event()

    async def on_goto(_url: str):
        nonlocal in_flight, max_observed
        in_flight += 1
        max_observed = max(max_observed, in_flight)
        if in_flight == 2:
            both_entered.set()
        await asyncio.wait_for(both_entered.wait(), timeout=1.0)
        in_flight -= 1

    runtime = _FakePlaywrightRuntime(contexts, lambda: _FakeContext(on_goto=on_goto, expandable=True))
    _install_fake_playwright(monkeypatch, runtime)

    svc = PlaywrightBrowserService(profile_dir=tmp_path / "prof", cdp_url="", max_concurrency=2, wait_ms=0)

    async def hook(page):
        await page.click_matching(re.compile(r"see more", re.IGNORECASE))

    r1, r2 = await asyncio.gather(
        svc.fetch_page("https://jobs.example.com/1", on_ready=hook),
        svc.fetch_page("https://jobs.example.com/2", on_ready=hook),
    )

    assert max_observed == 2
    assert len(contexts) == 1
    assert contexts[0].closed is False
    assert len(contexts[0].routes) == 1
    assert all(p.closed for p in contexts[0].pages)
    assert "Expanded details." in r1.text
    assert "Expanded details." in r2.text

    await svc.close()
    assert contexts[0].closed is True
    assert runtime.stopped is True


@pytest.mark.asyncio
async def test_playwright_route_aborts_heavy_assets():
    actions: list[str] = []

    class _FakeRoute:
        def __init__(self, rtype: str):
            self.request = types.SimpleNamespace(resource_type=rtype)

        async def abort(self):
            actions.append(f"abort:{self.request.resource_type}")

        async def continue_(self):
            actions.append(f"continue:{self.request.resource_type}")

    await _abort_heavy_assets(_FakeRoute("image"))
    await _abort_heavy_assets(_FakeRoute("font"))
    await _abort_heavy_assets(_FakeRoute("document"))

    assert actions == ["abort:image", "abort:font", "continue:document"]


@pytest.mark.asyncio
async def test_playwright_raises_unavailable_when_missing(monkeypatch, tmp_path):
    monkeypatch.setattr("services.browser.playwright_browser.is_playwright_installed", lambda: False)
    svc = PlaywrightBrowserService(profile_dir=tmp_path / "prof", cdp_url="")
    with pytest.raises(EngineUnavailableError):
        await svc.fetch_page("https://example.com")


@pytest.mark.asyncio
async def test_playwright_navigation_error_closes_tab_and_keeps_context(monkeypatch, tmp_path):
    contexts: list[_FakeContext] = []

    async def on_goto(url: str):
        if "bad" in url:
            raise RuntimeError("ERR_CONNECTION_REFUSED")

    runtime = _FakePlaywrightRuntime(contexts, lambda: _FakeContext(on_goto=on_goto))
    _install_fake_playwright(monkeypatch, runtime)

    svc = PlaywrightBrowserService(profile_dir=tmp_path / "prof", cdp_url="", wait_ms=0)
    with pytest.raises(EngineExecutionError, match="navigation failed"):
        await svc.fetch_page("https://bad.example.com/1")

    assert len(contexts) == 1
    assert contexts[0].closed is False
    assert contexts[0].pages[0].closed is True

    res = await svc.fetch_page("https://good.example.com/2")
    assert res.status_code == 200
    assert len(contexts) == 1

    await svc.close()


def test_is_playwright_installed_handles_missing_parent_package(monkeypatch):
    def fake_find_spec(_name: str):
        raise ModuleNotFoundError("No module named 'playwright'")

    monkeypatch.setattr("importlib.util.find_spec", fake_find_spec)
    assert is_playwright_installed() is False
