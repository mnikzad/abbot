from tools.job_scraper.parser import looks_expired, parse_job_html


def test_parse_job_html_extracts_json_ld_and_hints():
    html = """
    <html>
      <head>
        <link rel="canonical" href="https://jobs.example.com/roles/123" />
        <script type="application/ld+json">
          {
            "@context": "https://schema.org/",
            "@type": "JobPosting",
            "title": "Staff Backend Engineer",
            "hiringOrganization": {"@type": "Organization", "name": "Acme Corp"},
            "description": "<p>Design and scale Python services and PostgreSQL event pipelines.</p>",
            "url": "https://jobs.example.com/roles/123/apply"
          }
        </script>
      </head>
      <body><main><p>Short body</p></main></body>
    </html>
    """
    text, hints = parse_job_html(html, "https://jobs.example.com/r/123")
    assert hints.title == "Staff Backend Engineer"
    assert hints.company == "Acme Corp"
    assert hints.canonical_url == "https://jobs.example.com/roles/123"
    assert hints.apply_url == "https://jobs.example.com/roles/123/apply"
    assert "Design and scale Python services" in text


def test_looks_expired_detects_closed_postings():
    assert looks_expired("This job posting is closed and no longer accepting applications.") is True
    assert looks_expired("We are hiring a Senior Engineer to join our platform team.") is False


def test_parse_job_html_strips_chrome_and_ignores_similar_jobs_links():
    from tools.job_scraper.parser import EXPAND_DESCRIPTION_RE

    assert EXPAND_DESCRIPTION_RE.search("… more")
    assert EXPAND_DESCRIPTION_RE.search("See more")

    html = f"""
    <html>
      <head><title>Full stack developer | Tresco Engineering | LinkedIn</title></head>
      <body>
        <nav>0 notifications Skip to search</nav>
        <main>
          <section aria-label="Primary content">
            <a href="https://www.linkedin.com/company/tresco-engineering/life/">Tresco Engineering</a>
            <p>{'Full stack developer building navigation systems for inland vessels across Europe. ' * 4}</p>
          </section>
          <div><h2>More jobs</h2><p>Unrelated similar job recommendations</p></div>
          <aside>
            <a href="https://www.linkedin.com/jobs/search-results/?origin=JOB_DETAILS_SIMILAR_JOBS_CARD">Easy Apply</a>
            <p>Looking for talent?</p>
          </aside>
          <footer>Select language</footer>
        </main>
      </body>
    </html>
    """
    text, hints = parse_job_html(html, "https://www.linkedin.com/jobs/view/4499827893/")
    assert hints.title == "Full stack developer"
    assert hints.company == "Tresco Engineering"
    assert hints.apply_url is None
    assert "0 notifications" not in text
    assert "More jobs" not in text
    assert "Looking for talent?" not in text
    assert "Select language" not in text
    assert "navigation systems" in text
