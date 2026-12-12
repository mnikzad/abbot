from __future__ import annotations

from services.web.base import PageContent
from services.web.detectors import detect_needs_human_reason, looks_unrendered
from tools.job_scraper.parser import looks_expired, parse_job_html


class JobPage:
    """Domain model representing a fetched job page and its extracted properties."""

    def __init__(self, content: PageContent) -> None:
        self._content = content
        self.text = content.text
        self.title: str | None = None
        self.company: str | None = None
        self.apply_url: str | None = None
        self.canonical_url = content.final_url
        self.warnings = list(content.warnings)

        if content.html:
            parsed_text, hints = parse_job_html(content.html, content.final_url)
            self.title = hints.title
            self.company = hints.company
            self.apply_url = hints.apply_url
            self.canonical_url = hints.canonical_url or content.final_url
            if parsed_text.strip() and (
                len(parsed_text.strip()) >= 200 or len(parsed_text) > len(self.text)
            ):
                self.text = parsed_text

    @property
    def status_code(self) -> int | None:
        return self._content.status_code

    @property
    def error(self) -> str | None:
        return self._content.error

    @property
    def is_not_found(self) -> bool:
        return self.status_code in (404, 410)

    @property
    def is_unauthorized(self) -> bool:
        return self.status_code == 401

    @property
    def is_http_error(self) -> bool:
        return self.status_code is not None and self.status_code >= 400

    @property
    def needs_human_reason(self) -> str | None:
        if self.is_unauthorized:
            return "login_required"
        if self.is_http_error or self.error or self.status_code is None:
            return None
        return detect_needs_human_reason(self._content.final_url, self.text)

    @property
    def is_expired(self) -> bool:
        return looks_expired(self.text)

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()

    @property
    def is_unrendered(self) -> bool:
        return bool(self._content.html and looks_unrendered(self._content.html, self.text))
