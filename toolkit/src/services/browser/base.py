from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Protocol, runtime_checkable

from services.web.base import PageContent


@runtime_checkable
class BrowserEngine(Protocol):
    """Protocol for interactive/rendered browser engines (Tier 2 & Phase 2)."""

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


__all__ = ["BrowserEngine", "get_profile_lock"]
