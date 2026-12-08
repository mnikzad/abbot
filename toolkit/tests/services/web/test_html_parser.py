from bs4 import BeautifulSoup

from services.web.html_parser import clean_text, extract_text, meta_content


def test_clean_text_prefers_main_and_strips_chrome():
    html = """
    <html>
      <body>
        <header>Nav Menu Home Jobs</header>
        <nav>Sidebar links</nav>
        <main>
          <h1>Senior Python Engineer</h1>
          <p>We are building distributed data pipelines and AI orchestration tools for enterprise teams.
          You will design resilient APIs, mentor engineers, and ship reliable software every week.</p>
          <script>console.log("ignore me")</script>
        </main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """
    text = clean_text(BeautifulSoup(html, "html.parser"))
    assert "Senior Python Engineer" in text
    assert "distributed data pipelines" in text
    assert "Nav Menu" not in text
    assert "Copyright 2026" not in text
    assert "console.log" not in text


def test_extract_text_and_meta_content():
    html = """
    <html>
      <head>
        <meta property="og:title" content="Platform Engineer" />
        <meta name="author" content="Acme" />
      </head>
      <body><p>Short body content</p></body>
    </html>
    """
    soup = BeautifulSoup(html, "html.parser")
    assert meta_content(soup, property_name="og:title") == "Platform Engineer"
    assert meta_content(soup, name="author") == "Acme"
    assert meta_content(soup, name="missing") is None
    assert extract_text(html) == "Short body content"
