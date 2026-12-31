import asyncio

import httpx

from app.main import app


async def request(method: str, url: str, **kwargs):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, url, **kwargs)


def test_invalid_url_is_rejected():
    response = asyncio.run(request("POST", "/shorten", json={"long_url": "not-a-url"}))
    assert response.status_code == 422


def test_docs_are_available():
    response = asyncio.run(request("GET", "/docs"))
    assert response.status_code == 200
