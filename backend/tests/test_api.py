import pytest
from fastapi.testclient import TestClient
from sqlalchemy import CheckConstraint, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.main import app


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = testing_session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_api_status(client):
    response = client.get("/api/v1/status")
    assert response.status_code == 200
    assert response.json()["service"] == "forsat-api"


def test_categories_returns_active_categories_in_sort_order(client, db_session):
    db_session.add_all([
        models.Category(title="دسته دوم", slug="second", sort_order=20),
        models.Category(title="دسته اول", slug="first", sort_order=10),
        models.Category(title="غیرفعال", slug="inactive", sort_order=5, is_active=False),
    ])
    db_session.commit()

    response = client.get("/api/v1/categories")

    assert response.status_code == 200
    items = response.json()["items"]
    assert [item["slug"] for item in items] == ["first", "second"]
    assert items[0]["title"] == "دسته اول"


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
