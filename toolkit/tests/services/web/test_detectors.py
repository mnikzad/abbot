from services.web.detectors import (
    detect_needs_human_reason,
    looks_auth_walled,
    looks_blocked,
    looks_captcha,
    looks_unrendered,
)


def test_looks_unrendered_detects_spa_shells():
    spa_html = '<html><body><div id="__next"></div><script src="/app.js"></script></body></html>'
    assert looks_unrendered(spa_html, "", min_chars=250) is True
    assert looks_unrendered(spa_html, "x" * 300, min_chars=250) is False


def test_looks_blocked_and_captcha_do_not_false_positive_on_long_pages():
    long_text = ("Senior Security Engineer role protecting against unusual traffic and CAPTCHA bots. " * 40)
    assert looks_blocked(long_text) is False
    assert looks_captcha(long_text) is False

    short_block = "Attention Required! Cloudflare Ray ID: 12345. Access denied."
    assert looks_blocked(short_block) is True
    assert detect_needs_human_reason("https://example.com/page", short_block) == "bot_wall"

    short_captcha = "Please verify you are human using Cloudflare Turnstile."
    assert looks_captcha(short_captcha) is True
    assert detect_needs_human_reason("https://example.com/page", short_captcha) == "captcha"


def test_looks_auth_walled():
    assert looks_auth_walled("https://www.linkedin.com/uas/login", "anything") is True
    assert (
        detect_needs_human_reason(
            "https://www.linkedin.com/jobs/view/123", "Sign in to view this job"
        )
        == "login_required"
    )
