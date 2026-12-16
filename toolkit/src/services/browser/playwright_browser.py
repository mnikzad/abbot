from __future__ import annotations

import asyncio
import importlib.util
import os
import re
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Any

from core.config import settings
from services.browser.base import OnReadyHook
from services.web.base import EngineExecutionError, EngineUnavailableError, PageContent
from services.web.html_parser import extract_text

_BLOCKED_RESOURCE_TYPES = frozenset({"image", "media", "font"})


def is_playwright_installed() -> bool:
    """Return True if the playwright Python package is importable."""
    try:
        return importlib.util.find_spec("playwright.async_api") is not None
    except (ModuleNotFoundError, ValueError):
        return False


async def _abort_heavy_assets(route: Any) -> None:
    if route.request.resource_type in _BLOCKED_RESOURCE_TYPES:
        await route.abort()
    else:
        await route.continue_()


class _PageHandle:
    """Exposes both InteractivePage primitives and the underlying Playwright Page (`raw`)."""

    def __init__(self, page: Any) -> None:
        self.raw = page

    async def click_matching(self, pattern: re.Pattern[str]) -> bool:
        for role in ("button", "link"):
            locator = self.raw.get_by_role(role, name=pattern)
            for idx in range(await locator.count()):
                candidate = locator.nth(idx)
                if await candidate.is_visible():
                    await candidate.click(timeout=5000)
                    await asyncio.sleep(0.3)
                    return True
        return False


class PlaywrightBrowserService:
    """Pure in-process Playwright browser service with bounded concurrent tabs."""

    name = "playwright"

    def __init__(
        self,
        *,
        profile_dir: Path | None = None,
        cdp_url: str | None = None,
        max_concurrency: int | None = None,
        timeout_seconds: int | None = None,
        settle_seconds: int | None = None,
        wait_ms: int | None = None,
    ) -> None:
        self.profile_dir = (profile_dir or settings.profile_dir).expanduser()
        self.cdp_url = settings.cdp_url if cdp_url is None else (cdp_url or None)
        self.max_concurrency = max(1, settings.playwright_max_concurrency if max_concurrency is None else max_concurrency)
        self.timeout_seconds = settings.render_timeout_seconds if timeout_seconds is None else timeout_seconds
        self.settle_seconds = settings.render_settle_seconds if settle_seconds is None else settle_seconds
        self.wait_ms = settings.render_wait_ms if wait_ms is None else wait_ms

        self._semaphore = asyncio.Semaphore(self.max_concurrency)
        self._startup_lock = asyncio.Lock()
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None

    def is_available(self) -> bool:
        return is_playwright_installed()

    def _persistent_launch_options(self) -> dict[str, Any]:
        self.profile_dir.mkdir(parents=True, exist_ok=True)
        exe = "/usr/bin/chromium" if Path("/usr/bin/chromium").exists() else None
        args = ["--no-sandbox"] if hasattr(os, "geteuid") and os.geteuid() == 0 else []
        return {
            "user_data_dir": str(self.profile_dir),
            "executable_path": exe,
            "headless": True,
            "args": args,
        }

    async def get_context(self) -> Any:
        """Return the shared persistent (or CDP) BrowserContext, starting it once."""
        if self._context is not None:
            return self._context
        async with self._startup_lock:
            if self._context is not None:
                return self._context
            try:
                from playwright.async_api import async_playwright
            except ImportError as exc:
                raise EngineUnavailableError("playwright package is not installed", tool="playwright") from exc

            pw = await async_playwright().start()
            try:
                if self.cdp_url:
                    browser = await pw.chromium.connect_over_cdp(self.cdp_url)
                    context = browser.contexts[0] if browser.contexts else await browser.new_context()
                    self._browser = browser
                else:
                    context = await pw.chromium.launch_persistent_context(
                        **self._persistent_launch_options()
                    )
                await context.route("**/*", _abort_heavy_assets)
                self._playwright = pw
                self._context = context
                return context
            except BaseException:
                with suppress(Exception):
                    await pw.stop()
                raise

    async def close(self) -> None:
        """Close the shared browser context and Playwright runtime."""
        if self._context is not None:
            with suppress(Exception):
                await self._context.close()
            self._context = None
        if self._browser is not None:
            with suppress(Exception):
                await self._browser.close()
            self._browser = None
        if self._playwright is not None:
            with suppress(Exception):
                await self._playwright.stop()
            self._playwright = None

    @asynccontextmanager
    async def page(self):
        """Acquire a concurrency slot and yield an isolated tab on the shared context."""
        async with self._semaphore:
            context = await self.get_context()
            pw_page = await context.new_page()
            try:
                yield pw_page
            finally:
                with suppress(Exception):
                    await pw_page.close()

    async def fetch(self, url: str) -> PageContent:
        return await self.fetch_page(url)

    async def fetch_page(
        self,
        url: str,
        *,
        wait_for_selector: str | None = None,
        min_chars: int = 250,
        on_ready: OnReadyHook | None = None,
    ) -> PageContent:
        """Navigate to url in a dedicated tab, run optional on_ready hook, and extract PageContent."""
        if not self.is_available():
            raise EngineUnavailableError("playwright package is not installed", tool="playwright")

        timeout_ms = float(self.timeout_seconds) * 1000.0
        settle_ms = float(self.settle_seconds) * 1000.0
        warnings: list[str] = []

        async with self.page() as pw_page:
            try:
                response = await pw_page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            except Exception as exc:
                raise EngineExecutionError(f"playwright navigation failed: {exc}", tool="playwright") from exc

            with suppress(Exception):
                await pw_page.wait_for_function(
                    "minChars => document.body && document.body.innerText.trim().length >= minChars",
                    arg=int(min_chars),
                    timeout=settle_ms,
                )

            if wait_for_selector:
                try:
                    await pw_page.wait_for_selector(wait_for_selector, timeout=timeout_ms)
                except Exception as exc:
                    raise EngineExecutionError(
                        f"playwright wait_for_selector failed ({wait_for_selector}): {exc}",
                        tool="playwright",
                    ) from exc

            if self.wait_ms > 0:
                await asyncio.sleep(self.wait_ms / 1000.0)

            if on_ready is not None:
                try:
                    await on_ready(_PageHandle(pw_page))
                except Exception as exc:
                    warnings.append(f"on_ready hook skipped: {exc}")

            html: str | None = None
            try:
                html = await pw_page.content()
            except Exception as exc:
                warnings.append(f"DOM HTML capture failed, falling back to inner_text: {exc}")

            text = extract_text(html) if html else ""
            if not text.strip():
                with suppress(Exception):
                    text = (await pw_page.inner_text("body")).strip()

            return PageContent(
                url=url,
                final_url=pw_page.url or url,
                status_code=response.status if response is not None else 200,
                html=html,
                text=text,
                warnings=warnings,
            )
