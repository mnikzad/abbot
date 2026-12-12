from services.web.base import PageContent
from tools.job_scraper.models import JobPage


def test_job_page_http_status_predicates():
    p404 = JobPage(PageContent(url="https://x.test", final_url="https://x.test", status_code=404))
    assert p404.is_not_found is True
    assert p404.is_unauthorized is False
    assert p404.is_http_error is True

    p401 = JobPage(PageContent(url="https://x.test", final_url="https://x.test", status_code=401))
    assert p401.is_unauthorized is True
    assert p401.needs_human_reason == "login_required"

    p500 = JobPage(PageContent(url="https://x.test", final_url="https://x.test", status_code=500))
    assert p500.is_http_error is True
    assert p500.needs_human_reason is None


def test_job_page_domain_checks_and_hints():
    expired = JobPage(
        PageContent(
            url="https://x.test/job",
            final_url="https://x.test/job",
            status_code=200,
            text="This job has expired and is no longer accepting applications.",
        )
    )
    assert expired.is_expired is True

    empty = JobPage(PageContent(url="https://x.test/job", final_url="https://x.test/job", status_code=200, text="   "))
    assert empty.is_empty is True

    spa = JobPage(
        PageContent(
            url="https://x.test/spa",
            final_url="https://x.test/spa",
            status_code=200,
            html='<html><body><div id="__next"></div></body></html>',
            text="",
        )
    )
    assert spa.is_unrendered is True


def test_job_page_prefers_cleaned_html_over_noisy_body_text():
    body_copy = "Full job details for backend engineers working on distributed services. " * 5
    page = JobPage(
        PageContent(
            url="https://x.test/job",
            final_url="https://x.test/job",
            status_code=200,
            html=f"<html><body><nav>Home Jobs</nav><main><p>{body_copy}</p></main><footer>Privacy</footer></body></html>",
            text=f"Home Jobs\n{body_copy}\nPrivacy\nSelect language",
        )
    )
    assert "Home Jobs" not in page.text
    assert "Select language" not in page.text
    assert "Full job details" in page.text
