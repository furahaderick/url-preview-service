import asyncio
import socket

import pytest

from app.services.validator_service import (
    resolve_and_validate_hostname,
    validate_redirect_url,
    validate_response_content_type,
    validate_url,
)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com",
        "http://example.com",
        "https://www.example.com/path",
        "https://example.com:8080",
        "https://8.8.8.8",
        "https://1.1.1.1",
        "https://[2606:4700:4700::1111]",
    ],
)
def test_valid_urls(url):
    assert validate_url(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not-a-url",
        "ftp://example.com",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "https://",
        "https://example",
        "https://localhost",
        "http://localhost:8000",
        "http://sub.localhost",
        "http://database",
        "http://server.internal",
        "http://printer.local",
        "http://myserver.lan",
        "http://example..com",
        "http://-example.com",
        "http://example-.com",
        "http://example.com:invalid",
    ],
)
def test_invalid_urls(url):
    assert validate_url(url) is False


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1",
        "http://10.0.0.1",
        "http://192.168.1.1",
        "http://172.16.0.1",
        "http://169.254.169.254",
        "http://0.0.0.0",
        "http://[::1]",
        "http://[::]",
        "http://[fe80::1]",
    ],
)
def test_non_global_ip_addresses_are_rejected(url):
    assert validate_url(url) is False


def test_url_with_trailing_dot():
    assert validate_url("https://example.com.") is True


def test_non_string_input():
    assert validate_url(None) is False  # pyright: ignore
    assert validate_url(123) is False  # pyright: ignore


def test_unicode_hostname():
    assert validate_url("https://例え.テスト") is True


# DNS Validation


def make_dns_result(ip: str):
    """Create a mocked getaddrinfo result."""
    return (
        socket.AF_INET6 if ":" in ip else socket.AF_INET,
        socket.SOCK_STREAM,
        socket.IPPROTO_TCP,
        "",
        (ip, 443, 0, 0) if ":" in ip else (ip, 443),
    )


class MockEventLoop:
    def __init__(self, results=None, error=None):
        self.results = results or []
        self.error = error

    async def getaddrinfo(self, *args, **kwargs):
        if self.error:
            raise self.error

        return self.results


@pytest.mark.asyncio
async def test_resolves_public_ipv4_addresses(monkeypatch):
    mock_loop = MockEventLoop(
        [
            make_dns_result("8.8.8.8"),
            make_dns_result("1.1.1.1"),
        ]
    )

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    result = await resolve_and_validate_hostname("example.com")

    assert result == ["8.8.8.8", "1.1.1.1"]


@pytest.mark.asyncio
async def test_resolves_public_ipv6_addresses(monkeypatch):
    mock_loop = MockEventLoop(
        [
            make_dns_result("2606:4700:4700::1111"),
        ]
    )

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    result = await resolve_and_validate_hostname("example.com")

    assert result == ["2606:4700:4700::1111"]


@pytest.mark.asyncio
async def test_rejects_private_ip(monkeypatch):
    mock_loop = MockEventLoop(
        [
            make_dns_result("192.168.1.10"),
        ]
    )

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    with pytest.raises(ValueError, match="non-global IP"):
        await resolve_and_validate_hostname("example.com")


@pytest.mark.asyncio
async def test_rejects_hostname_with_mixed_public_and_private_ips(monkeypatch):
    mock_loop = MockEventLoop(
        [
            make_dns_result("8.8.8.8"),
            make_dns_result("192.168.1.10"),
        ]
    )

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    with pytest.raises(ValueError, match="non-global IP"):
        await resolve_and_validate_hostname("example.com")


@pytest.mark.asyncio
async def test_rejects_loopback_ip(monkeypatch):
    mock_loop = MockEventLoop(
        [
            make_dns_result("127.0.0.1"),
        ]
    )

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    with pytest.raises(ValueError, match="non-global IP"):
        await resolve_and_validate_hostname("example.com")


@pytest.mark.asyncio
async def test_rejects_link_local_ip(monkeypatch):
    mock_loop = MockEventLoop(
        [
            make_dns_result("169.254.169.254"),
        ]
    )

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    with pytest.raises(ValueError, match="non-global IP"):
        await resolve_and_validate_hostname("example.com")


@pytest.mark.asyncio
async def test_rejects_dns_resolution_failure(monkeypatch):
    mock_loop = MockEventLoop(error=socket.gaierror("DNS lookup failed"))

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    with pytest.raises(ValueError, match="DNS resolution failed"):
        await resolve_and_validate_hostname("unknown.example")


@pytest.mark.asyncio
async def test_rejects_empty_dns_results(monkeypatch):
    mock_loop = MockEventLoop(results=[])

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    with pytest.raises(ValueError, match="No IP addresses"):
        await resolve_and_validate_hostname("example.com")


@pytest.mark.asyncio
async def test_removes_duplicate_addresses(monkeypatch):
    mock_loop = MockEventLoop(
        [
            make_dns_result("8.8.8.8"),
            make_dns_result("8.8.8.8"),
        ]
    )

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    result = await resolve_and_validate_hostname("example.com")

    assert result == ["8.8.8.8"]


@pytest.mark.asyncio
async def test_rejects_empty_hostname():
    with pytest.raises(ValueError):
        await resolve_and_validate_hostname("")


@pytest.mark.asyncio
async def test_rejects_whitespace_hostname():
    with pytest.raises(ValueError):
        await resolve_and_validate_hostname("   ")


@pytest.mark.asyncio
async def test_dns_resolution_timeout(monkeypatch):
    class MockEventLoop:
        async def getaddrinfo(self, *args, **kwargs):
            await asyncio.sleep(10)

    mock_loop = MockEventLoop()

    monkeypatch.setattr(
        "app.services.validator_service.asyncio.get_running_loop",
        lambda: mock_loop,
    )

    monkeypatch.setattr(
        "app.services.validator_service.DNS_TIMEOUT_SECONDS",
        0.01,
    )

    with pytest.raises(TimeoutError, match="DNS resolution timed out"):
        await resolve_and_validate_hostname("example.com")


# Redirect URL validation tests
BASE_URL = "https://example.com/blog/article"


def test_absolute_redirect_url():
    location = "https://other-example.com/page"

    result = validate_redirect_url(BASE_URL, location)

    assert result == "https://other-example.com/page"


def test_relative_redirect_path():
    location = "next-page"

    result = validate_redirect_url(BASE_URL, location)

    assert result == "https://example.com/blog/next-page"


def test_root_relative_redirect_path():
    location = "/about"

    result = validate_redirect_url(BASE_URL, location)

    assert result == "https://example.com/about"


def test_redirect_to_localhost_is_rejected():
    location = "http://localhost/admin"

    with pytest.raises(ValueError):
        validate_redirect_url(BASE_URL, location)


def test_redirect_to_private_ip_is_rejected():
    location = "http://192.168.1.1/admin"

    with pytest.raises(ValueError):
        validate_redirect_url(BASE_URL, location)


def test_redirect_to_unsupported_scheme_is_rejected():
    location = "ftp://example.com/file"

    with pytest.raises(ValueError):
        validate_redirect_url(BASE_URL, location)


def test_redirect_with_invalid_port_is_rejected():
    location = "https://example.com:99999/page"

    with pytest.raises(ValueError):
        validate_redirect_url(BASE_URL, location)


def test_empty_redirect_location_is_rejected():
    with pytest.raises(ValueError):
        validate_redirect_url(BASE_URL, "")


# Response Content-Type validation tests
def test_accepts_html_content_type():
    validate_response_content_type("text/html")


def test_accepts_html_with_charset():
    validate_response_content_type("text/html; charset=utf-8")


def test_accepts_html_case_insensitively():
    validate_response_content_type("Text/HTML; Charset=UTF-8")


def test_rejects_json_content_type():
    with pytest.raises(ValueError, match="Unsupported"):
        validate_response_content_type("application/json")


def test_rejects_png_content_type():
    with pytest.raises(ValueError, match="Unsupported"):
        validate_response_content_type("image/png")


def test_rejects_missing_content_type():
    with pytest.raises(ValueError, match="Missing"):
        validate_response_content_type(None)


def test_rejects_empty_content_type():
    with pytest.raises(ValueError, match="Missing"):
        validate_response_content_type("")


def test_rejects_whitespace_content_type():
    with pytest.raises(ValueError, match="Missing"):
        validate_response_content_type("   ")


def test_invalid_current_url_is_rejected():
    with pytest.raises(ValueError, match="Invalid current URL"):
        validate_redirect_url(
            "http://localhost/page",
            "/about",
        )


def test_unsupported_current_url_scheme_is_rejected():
    with pytest.raises(ValueError, match="Invalid current URL"):
        validate_redirect_url(
            "ftp://example.com/page",
            "/about",
        )


def test_empty_current_url_is_rejected():
    with pytest.raises(ValueError, match="Current URL"):
        validate_redirect_url("", "/about")
