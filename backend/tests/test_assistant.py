from fastapi.testclient import TestClient

from app.core import settings
from app.main import app


def test_assistant_uses_local_fallback_when_ai_is_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "ai_api_key", "")
    response = TestClient(app).post(
        "/api/v1/assistant/suggest",
        json={"description": "شیر آب آشپزخانه نشتی دارد"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "rules"
    assert "لوله‌کشی و رفع نشتی" in payload["suggestions"]


def test_assistant_rejects_too_short_description():
    response = TestClient(app).post(
        "/api/v1/assistant/suggest",
        json={"description": "آب"},
    )
    assert response.status_code == 422
