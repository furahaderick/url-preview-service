async def test_get_preview(client):
    response = await client.post(
        "/internal/v1/previews", json={"url": "https://www.google.com/"}
    )
    assert response.status_code == 200
    assert response.json() == {
        "url": "https://www.google.com/",
        "title": "Mock title",
        "description": "Mock description",
        "favicon": None,
    }


async def test_get_preview_invalid_url(client):
    response = await client.post("/internal/v1/previews", json={"url": "not-a-url"})

    assert response.status_code == 422
