from fastapi.testclient import TestClient

from app.main import app


def test_home_page():
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "Image to Video" in response.text
