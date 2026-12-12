from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Protocol, runtime_checkable

from services.web.base import PageContent


@runtime_checkable
class InteractivePage(Protocol):
    """Minimal page-interaction interface exposed to on_ready callbacks."""

    async def click_matching(self, pattern: re.Pattern[str]) -> bool:
        """Click the first visible button or link matching pattern."""
        ...


OnReadyHook = Callable[[InteractivePage], Awaitable[None]]


@runtime_checkable
class BrowserEngine(Protocol):
    """Protocol for pure rendered-browser engines."""

    name: str

    def is_available(self) -> bool:
        """Return True if the browser engine is available in this runtime."""
        ...

    async def fetch_page(
        self,
        url: str,
        *,
        wait_for_selector: str | None = None,
        min_chars: int = 250,
        on_ready: OnReadyHook | None = None,
    ) -> PageContent:
        """Open URL in a rendered browser and return extracted PageContent."""
        ...


_PROFILE_LOCKS: dict[Path, asyncio.Lock] = {}


def get_profile_lock(profile_dir: Path) -> asyncio.Lock:
    """Return a per-profile asyncio.Lock to prevent Chromium profile lock collisions."""
    resolved = profile_dir.expanduser().resolve()
    lock = _PROFILE_LOCKS.get(resolved)
    if lock is None:
        lock = asyncio.Lock()
        _PROFILE_LOCKS[resolved] = lock
    return lock


__all__ = ["BrowserEngine", "InteractivePage", "OnReadyHook", "get_profile_lock"]
