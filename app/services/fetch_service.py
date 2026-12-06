from urllib.parse import urlsplit

import httpx

from app.services.validator_service import (
    resolve_and_validate_hostname,
    validate_redirect_url,
    validate_response_content_type,
    validate_url,
)

DEFAULT_MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 5

REDIRECT_STATUSES = {301, 302, 303, 307, 308}


async def read_limited_response(
    response: httpx.Response,
    max_bytes: int = DEFAULT_MAX_BYTES,
) -> bytes:
    """
    Read an HTTP response incrementally with a maximum size limit.
    """
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, int):
        raise TypeError("max_bytes must be a positive integer")

    if max_bytes <= 0:
        raise ValueError("max_bytes must be greater than zero")

    chunks: list[bytes] = []
    total_bytes = 0

    async for chunk in response.aiter_bytes():
        if total_bytes + len(chunk) > max_bytes:
            raise ValueError(
                f"Response exceeds maximum allowed size of {max_bytes} bytes"
            )

        chunks.append(chunk)
        total_bytes += len(chunk)

    return b"".join(chunks)


async def fetch_preview_html(url: str) -> tuple[str, str]:
    """
    Fetch HTML from a URL with URL validation, DNS validation,
    redirect validation, content-type validation and size limits.

    Returns:
        A tuple containing (html, final_url).

    Raises:
        ValueError: If URL validation, DNS validation,
                    redirect validation, content-type validation,
                    or size validation fails.

        httpx.HTTPError: If an HTTP request fails.
    """
    if not validate_url(url):
        raise ValueError(f"Invalid initial URL: {url}")

    current_url = url
    redirects_followed = 0

    timeout = httpx.Timeout(
        15.0,
        connect=5.0,
    )

    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        while True:
            # Validate the current URL before every request.
            if not validate_url(current_url):
                raise ValueError(f"Invalid URL: {current_url}")

            # Resolve and validate every hostname independently.
            hostname = urlsplit(current_url).hostname

            if not hostname:
                raise ValueError(f"URL has no hostname: {current_url}")

            await resolve_and_validate_hostname(hostname)

            # Stream the response instead of downloading it all at once.
            async with client.stream(
                "GET",
                current_url,
                follow_redirects=False,
            ) as response:
                # Handle redirects manually.
                if response.status_code in REDIRECT_STATUSES:
                    if redirects_followed >= MAX_REDIRECTS:
                        raise ValueError(
                            f"Maximum of {MAX_REDIRECTS} redirects exceeded"
                        )

                    location = response.headers.get("Location")

                    if not location:
                        raise ValueError("Redirect response is missing Location header")

                    next_url = validate_redirect_url(
                        current_url,
                        location,
                    )

                    redirects_followed += 1
                    current_url = next_url

                    continue

                # Raise for unsuccessful non-redirect responses.
                response.raise_for_status()

                # Only accept HTML responses.
                validate_response_content_type(response.headers.get("Content-Type"))

                # Read incrementally with the existing size limit.
                body = await read_limited_response(
                    response, max_bytes=DEFAULT_MAX_BYTES
                )

                # Decode using the response charset, defaulting to UTF-8.
                encoding = response.encoding or "utf-8"

                try:
                    html = body.decode(
                        encoding,
                        errors="replace",
                    )
                except LookupError:
                    # Unknown charset: use UTF-8 as a safe fallback.
                    html = body.decode(
                        "utf-8",
                        errors="replace",
                    )

                return html, current_url
