from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

from core.exceptions import EngineUnavailableError, ToolExecutionError


class EngineExecutionError(ToolExecutionError):
    """Raised when a low-level fetcher or browser engine fails during execution."""

    status_code = 502


@dataclass(slots=True)
class PageContent:
    """Raw page content returned by a PageFetcher or BrowserEngine."""

    url: str
    final_url: str
    status_code: int | None = None
    html: str | None = None
    text: str = ""
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


@runtime_checkable
class PageFetcher(Protocol):
    """Protocol for Tier 1 / generic page fetchers."""

    name: str

    async def fetch(self, url: str) -> PageContent:
        """Fetch the target URL and return raw PageContent."""
        ...


__all__ = [
    "EngineExecutionError",
    "EngineUnavailableError",
    "PageContent",
    "PageFetcher",
]
