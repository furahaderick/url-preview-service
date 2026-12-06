import httpx
import pytest

from app.services import fetch_service
from app.services.fetch_service import read_limited_response


class MockAsyncStream(httpx.AsyncByteStream):
    def __init__(self, chunks: list[bytes]):
        self.chunks = chunks

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk

    async def aclose(self):
        pass


def create_response(chunks: list[bytes]) -> httpx.Response:
    return httpx.Response(
        status_code=200,
        stream=MockAsyncStream(chunks),
    )


@pytest.mark.asyncio
async def test_small_response_succeeds():
    response = create_response([b"Hello world"])

    result = await read_limited_response(
        response,
        max_bytes=100,
    )

    assert result == b"Hello world"


@pytest.mark.asyncio
async def test_response_exactly_at_limit_succeeds():
    response = create_response([b"Hello", b"World"])

    result = await read_limited_response(
        response,
        max_bytes=10,
    )

    assert result == b"HelloWorld"


@pytest.mark.asyncio
async def test_response_exceeding_limit_fails():
    response = create_response([b"Hello World!"])

    with pytest.raises(ValueError, match="exceeds maximum"):
        await read_limited_response(
            response,
            max_bytes=10,
        )


@pytest.mark.asyncio
async def test_multiple_chunks_exceeding_limit_fails():
    response = create_response(
        [
            b"Hello",
            b" ",
            b"World",
            b"!",
        ]
    )

    with pytest.raises(ValueError, match="exceeds maximum"):
        await read_limited_response(
            response,
            max_bytes=10,
        )


@pytest.mark.asyncio
async def test_zero_limit_is_rejected():
    response = create_response([b"Hello"])

    with pytest.raises(ValueError, match="greater than zero"):
        await read_limited_response(
            response,
            max_bytes=0,
        )


@pytest.mark.asyncio
async def test_negative_limit_is_rejected():
    response = create_response([b"Hello"])

    with pytest.raises(ValueError, match="greater than zero"):
        await read_limited_response(
            response,
            max_bytes=-1,
        )


@pytest.mark.asyncio
async def test_non_integer_limit_is_rejected():
    response = create_response([b"Hello"])

    with pytest.raises(ValueError, match="positive integer"):
        await read_limited_response(
            response,
            max_bytes=10.5,  # pyright: ignore
        )


@pytest.mark.asyncio
async def test_boolean_limit_is_rejected():
    response = create_response([b"Hello"])

    with pytest.raises(ValueError, match="positive integer"):
        await read_limited_response(
            response,
            max_bytes=True,
        )


BASE_URL = "https://example.com/page"


@pytest.fixture
def mock_dns(monkeypatch):
    async def fake_resolve(hostname: str) -> list[str]:
        return ["93.184.216.34"]

    monkeypatch.setattr(
        fetch_service,
        "resolve_and_validate_hostname",
        fake_resolve,
    )


def install_mock_transport(monkeypatch, handler):
    """
    Replace AsyncClient with one using HTTPX MockTransport.
    """
    real_async_client = httpx.AsyncClient

    def mock_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_async_client(*args, **kwargs)

    monkeypatch.setattr(
        fetch_service.httpx,
        "AsyncClient",
        mock_client,
    )


@pytest.mark.asyncio
async def test_successfully_fetches_html(monkeypatch, mock_dns):
    def handler(request):
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            content=b"<html><body>Hello</body></html>",
        )

    install_mock_transport(monkeypatch, handler)

    html, final_url = await fetch_service.fetch_preview_html(BASE_URL)

    assert html == "<html><body>Hello</body></html>"
    assert final_url == BASE_URL


@pytest.mark.asyncio
async def test_rejects_invalid_initial_url():
    with pytest.raises(ValueError, match="Invalid initial URL"):
        await fetch_service.fetch_preview_html("http://localhost/admin")


@pytest.mark.asyncio
async def test_follows_one_redirect(monkeypatch, mock_dns):
    def handler(request):
        if request.url.path == "/page":
            return httpx.Response(
                302,
                headers={"Location": "/final"},
            )

        return httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            content=b"<html>Final page</html>",
        )

    install_mock_transport(monkeypatch, handler)

    html, final_url = await fetch_service.fetch_preview_html(BASE_URL)

    assert html == "<html>Final page</html>"
    assert final_url == "https://example.com/final"


@pytest.mark.asyncio
async def test_rejects_redirect_to_localhost(monkeypatch, mock_dns):
    def handler(request):
        return httpx.Response(
            302,
            headers={"Location": "http://localhost/admin"},
        )

    install_mock_transport(monkeypatch, handler)

    with pytest.raises(ValueError):
        await fetch_service.fetch_preview_html(BASE_URL)


@pytest.mark.asyncio
async def test_rejects_more_than_five_redirects(
    monkeypatch,
    mock_dns,
):
    request_count = 0

    def handler(request):
        nonlocal request_count
        request_count += 1

        return httpx.Response(
            302,
            headers={"Location": f"/redirect-{request_count}"},
        )

    install_mock_transport(monkeypatch, handler)

    with pytest.raises(ValueError, match="Maximum"):
        await fetch_service.fetch_preview_html(BASE_URL)

    assert request_count == 6


@pytest.mark.asyncio
async def test_rejects_non_html_content(monkeypatch, mock_dns):
    def handler(request):
        return httpx.Response(
            200,
            headers={"Content-Type": "application/json"},
            content=b'{"message": "hello"}',
        )

    install_mock_transport(monkeypatch, handler)

    with pytest.raises(ValueError, match="Unsupported"):
        await fetch_service.fetch_preview_html(BASE_URL)


@pytest.mark.asyncio
async def test_rejects_oversized_response(monkeypatch, mock_dns):
    def handler(request):
        return httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            content=b"<html>123456789</html>",
        )

    install_mock_transport(monkeypatch, handler)

    monkeypatch.setattr(
        fetch_service,
        "DEFAULT_MAX_BYTES",
        10,
    )

    with pytest.raises(ValueError, match="exceeds maximum"):
        await fetch_service.fetch_preview_html(BASE_URL)


@pytest.mark.asyncio
async def test_handles_connection_errors(monkeypatch, mock_dns):
    def handler(request):
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    install_mock_transport(monkeypatch, handler)

    with pytest.raises(httpx.ConnectError):
        await fetch_service.fetch_preview_html(BASE_URL)


@pytest.mark.asyncio
async def test_handles_timeouts(monkeypatch, mock_dns):
    def handler(request):
        raise httpx.ConnectTimeout(
            "Connection timed out",
            request=request,
        )

    install_mock_transport(monkeypatch, handler)

    with pytest.raises(httpx.TimeoutException):
        await fetch_service.fetch_preview_html(BASE_URL)


@pytest.mark.asyncio
async def test_rejects_redirect_without_location(monkeypatch, mock_dns):
    def handler(request):
        return httpx.Response(302)

    install_mock_transport(monkeypatch, handler)

    with pytest.raises(ValueError, match="missing Location"):
        await fetch_service.fetch_preview_html(BASE_URL)
