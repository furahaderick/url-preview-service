from app.services.extractor_service import extract_metadata

PAGE_URL = "https://example.com/blog/article"


def test_all_metadata_present():
    html = """
    <html>
    <head>
        <meta property="og:title" content="OG Title">
        <meta property="og:description" content="OG Description">
        <link rel="icon" href="https://cdn.example.com/favicon.png">
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert str(result.url) == PAGE_URL
    assert str(result.title) == "OG Title"
    assert result.description == "OG Description"
    assert str(result.favicon) == "https://cdn.example.com/favicon.png"


def test_missing_og_title_falls_back_to_html_title():
    html = """
    <html>
    <head>
        <title>HTML Title</title>
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert result.title == "HTML Title"


def test_missing_og_description_falls_back_to_meta_description():
    html = """
    <html>
    <head>
        <meta name="description" content="Meta Description">
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert result.description == "Meta Description"


def test_missing_all_title_tags():
    html = "<html><head></head></html>"

    result = extract_metadata(html, PAGE_URL)

    assert result.title is None


def test_missing_all_description_tags():
    html = "<html><head></head></html>"

    result = extract_metadata(html, PAGE_URL)

    assert result.description is None


def test_relative_favicon():
    html = """
    <html>
    <head>
        <link rel="icon" href="/assets/favicon.png">
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert str(result.favicon) == ("https://example.com/assets/favicon.png")


def test_missing_favicon_uses_default():
    html = "<html><head></head></html>"

    result = extract_metadata(html, PAGE_URL)

    assert str(result.favicon) == ("https://example.com/favicon.ico")


def test_shortcut_icon_fallback():
    html = """
    <html>
    <head>
        <link rel="shortcut icon" href="/old.ico">
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert str(result.favicon) == "https://example.com/old.ico"


def test_empty_metadata_falls_back():
    html = """
    <html>
    <head>
        <meta property="og:title" content=" ">
        <meta property="og:description" content="">
        <title>Fallback Title</title>
        <meta name="description" content="Fallback Description">
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert result.title == "Fallback Title"
    assert result.description == "Fallback Description"


def test_empty_metadata_without_fallback():
    html = """
    <html>
    <head>
        <meta property="og:title" content="">
        <meta property="og:description" content=" ">
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert result.title is None
    assert result.description is None


def test_icon_preferred_over_shortcut_icon():
    html = """
    <html>
    <head>
        <link rel="shortcut icon" href="/shortcut.ico">
        <link rel="icon" href="/preferred.png">
    </head>
    </html>
    """

    result = extract_metadata(html, PAGE_URL)

    assert str(result.favicon) == ("https://example.com/preferred.png")
