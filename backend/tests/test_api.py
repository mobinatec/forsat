from fastapi.testclient import TestClient
from sqlalchemy import CheckConstraint

from app.db import Base
from app import models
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


def test_order_and_quote_tables_are_registered():
    assert "orders" in Base.metadata.tables
    assert "quotes" in Base.metadata.tables
    assert "customer_id" in Base.metadata.tables["orders"].columns
    assert "price_rial" in Base.metadata.tables["quotes"].columns


def test_order_and_quote_have_database_level_status_constraints():
    order_constraints = {
        c.name for c in Base.metadata.tables["orders"].constraints
        if isinstance(c, CheckConstraint)
    }
    quote_constraints = {
        c.name for c in Base.metadata.tables["quotes"].constraints
        if isinstance(c, CheckConstraint)
    }
    assert "ck_orders_status" in order_constraints
    assert "ck_quotes_status" in quote_constraints
