from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_invalid_url_is_rejected():
    response = client.post("/shorten", json={"long_url": "not-a-url"})
    assert response.status_code == 422


def test_docs_are_available():
    assert client.get("/docs").status_code == 200
