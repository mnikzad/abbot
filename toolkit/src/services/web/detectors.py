from __future__ import annotations

import re
from urllib.parse import urlparse

from core.config import settings

_NEEDS_JS_PHRASES = re.compile(
    r"(enable\s+javascript|javascript\s+is\s+(?:required|disabled)|"
    r"requires\s+javascript|without\s+javascript)",
    re.IGNORECASE,
)

_SPA_ROOT = re.compile(
    r"<(?:app-root|ng-view)[\s>]"
    r"|<div[^>]*\b(?:id=[\"'](?:root|app|__next|__nuxt)[\"']|ng-version|data-reactroot)",
    re.IGNORECASE,
)

_BLOCK_PAGE = re.compile(
    r"(ray\s?id|just\s+a\s+moment|checking\s+your\s+browser|attention\s+required|"
    r"access\s+denied|you\s+have\s+been\s+blocked|unusual\s+traffic|"
    r"enable\s+cookies\s+to\s+continue|request\s+blocked)",
    re.IGNORECASE,
)

_CAPTCHA_PAGE = re.compile(
    r"(verify\s+you\s+are\s+human|i\s+am\s+not\s+a\s+robot|recaptcha|hcaptcha|"
    r"cloudflare\s+turnstile|complete\s+the\s+security\s+check|captcha)",
    re.IGNORECASE,
)

_AUTH_URL_PATTERNS = re.compile(
    r"(?:/authwall|/uas/login|/login|/signin|/checkpoint/challenge)",
    re.IGNORECASE,
)

_AUTH_TEXT_PATTERNS = re.compile(
    r"(sign\s+in\s+to\s+view|join\s+now\s+to\s+see|log\s+in\s+to\s+continue|"
    r"sign\s+in\s+to\s+apply|join\s+linkedin|create\s+an\s+account\s+to\s+view)",
    re.IGNORECASE,
)

_BLOCK_PAGE_MAX_CHARS = 2000
_AUTH_PAGE_MAX_CHARS = 2500


def looks_unrendered(html: str, text: str, *, min_chars: int | None = None) -> bool:
    """True when an HTTP 200 response is a JS shell rather than rendered content."""
    threshold = settings.min_chars if min_chars is None else min_chars
    if len(text) >= threshold:
        return False
    if _NEEDS_JS_PHRASES.search(html):
        return True
    return bool(_SPA_ROOT.search(html))


def looks_blocked(text: str) -> bool:
    """True when the text is a bot-protection interstitial, not a real page."""
    return len(text) <= _BLOCK_PAGE_MAX_CHARS and bool(_BLOCK_PAGE.search(text))


def looks_captcha(text: str) -> bool:
    """True when the text presents an interactive CAPTCHA challenge."""
    return len(text) <= _BLOCK_PAGE_MAX_CHARS and bool(_CAPTCHA_PAGE.search(text))


def looks_auth_walled(url: str, text: str) -> bool:
    """True when the URL or thin page text indicates a login/auth wall."""
    parsed_path = urlparse(url).path
    if _AUTH_URL_PATTERNS.search(parsed_path):
        return True
    if len(text) <= _AUTH_PAGE_MAX_CHARS and _AUTH_TEXT_PATTERNS.search(text):
        return True
    return False


def detect_needs_human_reason(url: str, text: str) -> str | None:
    """Return 'captcha', 'login_required', or 'bot_wall' if gated."""
    if looks_captcha(text):
        return "captcha"
    if looks_auth_walled(url, text):
        return "login_required"
    if looks_blocked(text):
        return "bot_wall"
    return None
