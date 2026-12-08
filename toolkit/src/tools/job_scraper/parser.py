from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from services.web.html_parser import clean_text, meta_content, visible_text

_EXPIRED_PATTERNS = re.compile(
    r"(no\s+longer\s+accepting\s+applications|this\s+job\s+(?:has\s+)?expired|"
    r"job\s+(?:posting\s+)?(?:is\s+)?closed|position\s+has\s+been\s+filled|"
    r"the\s+job\s+you\s+are\s+looking\s+for\s+is\s+no\s+longer\s+available)",
    re.IGNORECASE,
)
_EXPIRED_PAGE_MAX_CHARS = 2500


@dataclass(slots=True)
class ExtractedHints:
    """Structured job metadata hints parsed from static or rendered HTML."""

    title: str | None = None
    company: str | None = None
    canonical_url: str | None = None
    apply_url: str | None = None
    json_ld_description: str | None = None


def looks_expired(text: str) -> bool:
    """True when a thin page explicitly states the job posting is closed/expired."""
    return len(text) <= _EXPIRED_PAGE_MAX_CHARS and bool(_EXPIRED_PATTERNS.search(text))


def _iter_json_ld_objects(data: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if isinstance(data, dict):
        items.append(data)
        graph = data.get("@graph")
        if isinstance(graph, list):
            for entry in graph:
                items.extend(_iter_json_ld_objects(entry))
    elif isinstance(data, list):
        for entry in data:
            items.extend(_iter_json_ld_objects(entry))
    return items


def _extract_json_ld_job(soup: BeautifulSoup) -> dict[str, Any] | None:
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text()
        if not raw or not raw.strip():
            continue
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        for obj in _iter_json_ld_objects(parsed):
            obj_type = obj.get("@type")
            if obj_type == "JobPosting" or (
                isinstance(obj_type, list) and "JobPosting" in obj_type
            ):
                return obj
    return None


def _extract_apply_url(soup: BeautifulSoup, base_url: str) -> str | None:
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue
        label = anchor.get_text(" ", strip=True).lower()
        classes = " ".join(anchor.get("class") or []).lower()
        if "apply" in label or "apply" in classes or "apply" in href.lower():
            resolved = urljoin(base_url, href)
            if resolved != base_url:
                return resolved
    return None


def extract_hints(soup: BeautifulSoup, base_url: str) -> ExtractedHints:
    """Extract job title, company, canonical URL, and apply URL hints from HTML."""
    hints = ExtractedHints(canonical_url=base_url)

    canonical_tag = soup.find("link", rel=lambda v: v and "canonical" in v)
    if canonical_tag and canonical_tag.get("href"):
        hints.canonical_url = urljoin(base_url, str(canonical_tag["href"]).strip())
    elif og_url := meta_content(soup, property_name="og:url"):
        hints.canonical_url = urljoin(base_url, og_url)

    job_ld = _extract_json_ld_job(soup)
    if job_ld:
        if isinstance(job_ld.get("title"), str) and job_ld["title"].strip():
            hints.title = job_ld["title"].strip()
        org = job_ld.get("hiringOrganization")
        if isinstance(org, dict) and isinstance(org.get("name"), str) and org["name"].strip():
            hints.company = org["name"].strip()
        if isinstance(job_ld.get("description"), str) and job_ld["description"].strip():
            desc_soup = BeautifulSoup(job_ld["description"], "html.parser")
            hints.json_ld_description = visible_text(desc_soup) or None
        if isinstance(job_ld.get("url"), str) and job_ld["url"].strip():
            hints.apply_url = urljoin(base_url, job_ld["url"].strip())

    if not hints.title:
        h1 = soup.find("h1")
        h1_text = h1.get_text(" ", strip=True) if h1 else ""
        og_title = meta_content(soup, property_name="og:title")
        title_tag = soup.title.get_text(" ", strip=True) if soup.title else ""
        hints.title = h1_text or og_title or title_tag or None

    if not hints.company:
        hints.company = (
            meta_content(soup, name="company")
            or meta_content(soup, property_name="og:site_name")
            or meta_content(soup, name="author")
        )

    if not hints.apply_url:
        hints.apply_url = _extract_apply_url(soup, base_url)

    return hints


def parse_job_html(html: str, url: str) -> tuple[str, ExtractedHints]:
    """Parse HTML into cleaned visible text and job-posting hints."""
    soup = BeautifulSoup(html, "html.parser")
    hints = extract_hints(soup, url)
    text = clean_text(soup)
    if hints.json_ld_description and len(hints.json_ld_description) > len(text):
        text = hints.json_ld_description
    return text, hints
