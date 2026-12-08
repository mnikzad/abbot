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
