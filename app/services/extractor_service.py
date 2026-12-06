from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from pydantic import AnyHttpUrl

from app.schemas.preview import PreviewResponse


def _get_meta_content(
    soup: BeautifulSoup,
    attribute: str,
    value: str,
) -> str | None:
    tag = soup.find("meta", attrs={attribute: value})

    if not tag:
        return None

    content = tag.get("content")

    if not isinstance(content, str):
        return None

    content = content.strip()

    return content or None


def _get_title(soup: BeautifulSoup) -> str | None:
    # First priority: Open Graph title
    title = _get_meta_content(
        soup,
        "property",
        "og:title",
    )

    if title:
        return title

    # Second priority: HTML title
    title_tag = soup.find("title")

    if not title_tag:
        return None

    title = title_tag.get_text(strip=True)

    return title or None


def _get_description(soup: BeautifulSoup) -> str | None:
    # First priority: Open Graph description
    description = _get_meta_content(
        soup,
        "property",
        "og:description",
    )

    if description:
        return description

    # Second priority: Meta description
    return _get_meta_content(
        soup,
        "name",
        "description",
    )


def _get_favicon(soup: BeautifulSoup, page_url: str) -> str:
    icon_links: list[tuple[list[str], str]] = []

    for link in soup.find_all("link"):
        raw_rel = link.get("rel")
        raw_href = link.get("href")

        if raw_rel is None or raw_href is None:
            continue

        if isinstance(raw_rel, str):
            rel = raw_rel.split()
        elif isinstance(raw_rel, list):
            rel = [item for item in raw_rel if isinstance(item, str)]
        else:
            continue

        href = str(raw_href).strip()

        if not href:
            continue

        normalized_rel = [item.lower() for item in rel]

        if "icon" in normalized_rel:
            icon_links.append((normalized_rel, href))

    def get_valid_url(href: str) -> str | None:
        resolved_url = urljoin(page_url, href)
        parsed_url = urlparse(resolved_url)

        if parsed_url.scheme.lower() not in ("http", "https"):
            return None

        if not parsed_url.netloc:
            return None

        return resolved_url

    # 1. Prefer rel="icon".
    for rel, href in icon_links:
        if "icon" in rel and "shortcut" not in rel:
            valid_url = get_valid_url(href)

            if valid_url:
                return valid_url

    # 2. Fall back to rel="shortcut icon".
    for rel, href in icon_links:
        if "shortcut" in rel and "icon" in rel:
            valid_url = get_valid_url(href)

            if valid_url:
                return valid_url

    # 3. Default favicon.
    return urljoin(page_url, "/favicon.ico")


def extract_metadata(html: str, page_url: str) -> PreviewResponse:
    """
    Extract metadata from HTML without making HTTP requests.
    """
    soup = BeautifulSoup(html, "html.parser")

    favicon = _get_favicon(soup, page_url)

    return PreviewResponse(
        url=AnyHttpUrl(page_url),
        title=_get_title(soup),
        description=_get_description(soup),
        favicon=AnyHttpUrl(favicon),
    )
