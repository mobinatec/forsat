from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_status():
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    assert response.json()["service"] == "forsat-api"


def test_categories_empty_until_database_catalog_is_enabled():
    response = client.get("/api/v1/categories")
    assert response.status_code == 200
    assert response.json() == {"items": []}
