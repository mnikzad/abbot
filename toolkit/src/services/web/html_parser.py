from __future__ import annotations

from typing import Any

from bs4 import BeautifulSoup

_MAIN_MIN_CHARS = 200


def visible_text(node: Any) -> str:
    """Return non-empty lines of visible text from a BeautifulSoup node."""
    text = node.get_text(separator="\n", strip=True)
    return "\n".join(line for line in text.split("\n") if line.strip())


def clean_text(soup: BeautifulSoup) -> str:
    """Extract readable page text, preferring <main> when substantial."""
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "aside"]):
        tag.decompose()

    main = soup.find("main")
    text = visible_text(main) if main is not None else ""

    if len(text) < _MAIN_MIN_CHARS:
        body = soup.find("body")
        if body is not None:
            fallback = visible_text(body)
            if len(fallback) > len(text):
                return fallback

    return text


def meta_content(
    soup: BeautifulSoup, *, property_name: str | None = None, name: str | None = None
) -> str | None:
    """Read a <meta> tag's content attribute by property or name."""
    attrs: dict[str, str] = {}
    if property_name:
        attrs["property"] = property_name
    if name:
        attrs["name"] = name
    tag = soup.find("meta", attrs=attrs)
    if tag and tag.get("content"):
        value = str(tag["content"]).strip()
        return value or None
    return None


def extract_text(html: str) -> str:
    """Parse raw HTML and return cleaned visible text."""
    return clean_text(BeautifulSoup(html, "html.parser"))
