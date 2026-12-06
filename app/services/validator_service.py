import asyncio
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit

_INTERNAL_SUFFIXES = (
    ".localhost",
    ".local",
    ".localdomain",
    ".internal",
    ".lan",
    ".home",
    ".test",
    ".invalid",
)


def _is_valid_hostname(hostname: str) -> bool:
    """Check whether a hostname has valid DNS hostname syntax."""
    if not hostname or len(hostname) > 253:
        return False

    # Remove trailing DNS root dot.
    hostname = hostname.rstrip(".")

    if not hostname:
        return False

    # Convert internationalized domain names to ASCII.
    try:
        hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError:
        return False

    # Reject single-label hostnames.
    if "." not in hostname:
        return False

    labels = hostname.split(".")

    for label in labels:
        if (
            not label
            or len(label) > 63
            or not re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]*[a-zA-Z0-9])?", label)
        ):
            return False

    return True


def validate_url(url: str) -> bool:
    """
    Validate a URL for safe HTTP/HTTPS usage.

    Checks:
    - HTTP and HTTPS schemes only.
    - Valid hostname.
    - No localhost or internal hostnames.
    - IP addresses must be globally routable.

    DNS resolution is intentionally not performed.

    Returns:
        True if valid, False otherwise.
    """
    if not isinstance(url, str) or not url.strip():
        return False

    try:
        parsed = urlsplit(url.strip())

        # Only HTTP and HTTPS are supported.
        if parsed.scheme.lower() not in ("http", "https"):
            return False

        if parsed.username is not None or parsed.password is not None:
            return False

        # Require a hostname.
        hostname = parsed.hostname

        if not hostname:
            return False

        hostname = hostname.lower().rstrip(".")

        # Reject localhost.
        if hostname == "localhost" or hostname.endswith(".localhost"):
            return False

        # Reject common internal hostname suffixes.
        if hostname.endswith(_INTERNAL_SUFFIXES):
            return False

        # Check whether the hostname is an IP address.
        try:
            ip = ipaddress.ip_address(hostname)
        except ValueError:
            ip = None

        if ip is not None:
            # Reject private, loopback, reserved, link-local,
            # and other non-globally-routable IP addresses.
            if not ip.is_global:
                return False
        else:
            # Validate regular DNS hostnames.
            if not _is_valid_hostname(hostname):
                return False

        # Validate the port if supplied.
        try:
            _ = parsed.port
        except ValueError:
            return False

        return True

    except (ValueError, UnicodeError):
        return False


DNS_TIMEOUT_SECONDS = 5


async def resolve_and_validate_hostname(
    hostname: str,
) -> list[str]:
    """
    Resolve a hostname asynchronously and validate all returned IPs.

    Raises:
        ValueError: If DNS resolution fails or returns unsafe IPs.
        TimeoutError: If DNS resolution exceeds the timeout.
    """
    if not isinstance(hostname, str) or not hostname.strip():
        raise ValueError("Hostname must be a non-empty string")

    hostname = hostname.strip()

    try:
        loop = asyncio.get_running_loop()

        results = await asyncio.wait_for(
            loop.getaddrinfo(
                hostname,
                None,
                family=socket.AF_UNSPEC,
                type=socket.SOCK_STREAM,
            ),
            timeout=DNS_TIMEOUT_SECONDS,
        )

    except TimeoutError as exc:
        raise TimeoutError(
            f"DNS resolution timed out for hostname: {hostname}"
        ) from exc

    except (socket.gaierror, OSError) as exc:
        raise ValueError(f"DNS resolution failed for hostname: {hostname}") from exc

    if not results:
        raise ValueError(f"No IP addresses found for hostname: {hostname}")

    validated_ips: list[str] = []

    for result in results:
        sockaddr = result[4]
        address = sockaddr[0]

        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise ValueError(
                f"Invalid IP address returned for hostname: {hostname}"
            ) from exc

        if not ip.is_global:
            raise ValueError(
                f"Hostname {hostname} resolves to a non-global IP address: {ip}"
            )

        ip_string = str(ip)

        if ip_string not in validated_ips:
            validated_ips.append(ip_string)

    return validated_ips


def validate_redirect_url(
    current_url: str,
    location: str,
) -> str:
    """
    Resolve and validate a redirect URL.

    Both the current URL and redirect destination must be valid.

    DNS resolution is intentionally not performed here.

    Raises:
        ValueError: If either URL is invalid.
    """
    if not isinstance(current_url, str) or not current_url.strip():
        raise ValueError("Current URL cannot be empty")

    if not validate_url(current_url):
        raise ValueError(f"Invalid current URL: {current_url}")

    if not isinstance(location, str) or not location.strip():
        raise ValueError("Redirect location cannot be empty")

    try:
        resolved_url = urljoin(current_url, location.strip())
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid redirect URL") from exc

    if not validate_url(resolved_url):
        raise ValueError(f"Redirect URL is not allowed: {resolved_url}")

    return resolved_url


def validate_response_content_type(
    content_type: str | None,
) -> None:
    """
    Validate that the response content type is HTML.

    Accepts:
        text/html
        text/html; charset=utf-8

    Raises:
        ValueError: If the content type is missing or unsupported.
    """
    if not content_type or not content_type.strip():
        raise ValueError("Missing response Content-Type header")

    media_type = content_type.split(";", maxsplit=1)[0].strip().lower()

    if media_type != "text/html":
        raise ValueError(f"Unsupported response Content-Type: {content_type}")
