from __future__ import annotations

import httpx

from core.config import settings
from services.web.base import PageContent


class HttpFetchService:
    """Tier 1 plain HTTP fetcher backed by httpx.AsyncClient."""

    name = "http"

    def __init__(
        self,
        *,
        timeout_seconds: float | None = None,
        user_agent: str | None = None,
    ) -> None:
        self.timeout_seconds = (
            settings.http_timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )
        self.user_agent = user_agent or settings.http_user_agent

    async def fetch(self, url: str) -> PageContent:
        """Fetch url with httpx and return raw PageContent."""
        headers = {"User-Agent": self.user_agent}
        try:
            async with httpx.AsyncClient(
                headers=headers,
                timeout=self.timeout_seconds,
                follow_redirects=True,
            ) as client:
                response = await client.get(url)
                return PageContent(
                    url=url,
                    final_url=str(response.url),
                    status_code=response.status_code,
                    html=response.text,
                )
        except httpx.HTTPError as exc:
            return PageContent(
                url=url,
                final_url=url,
                error=f"{type(exc).__name__}: {exc}".strip(": "),
            )
