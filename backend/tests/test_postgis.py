import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app import models
from app.db import get_db
from app.main import app
from app.security import get_current_user


DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="TEST_DATABASE_URL is not configured")


@pytest.fixture
def postgis_session() -> Generator[Session, None, None]:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        engine.dispose()


def test_postgis_location_write_and_nearby_search(postgis_session: Session):
    user = models.User(phone="+989199900001")
    category = models.Category(title="تست مکانی", slug="postgis-integration-test")
    outsider = models.User(phone="+989199900002")
    postgis_session.add_all([user, outsider, category])
    postgis_session.flush()
    provider = models.ProviderProfile(
        user_id=user.id,
        is_verified=True,
        verification_status="approved",
        is_accepting_orders=True,
    )
    postgis_session.add(provider)
    postgis_session.flush()
    service = models.Service(
        provider_id=provider.id,
        category_id=category.id,
        title="تعمیرکار نزدیک",
        description="آزمون جست‌وجوی مکانی",
        pricing_mode="quote",
    )
    postgis_session.add(service)
    postgis_session.commit()

    def override_db():
        yield postgis_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        with TestClient(app) as client:
            created = client.post(
                f"/api/v1/services/{service.id}/locations",
                params={
                    "latitude": 35.7000,
                    "longitude": 51.4000,
                    "label": "مرکز شهر",
                    "radius_meters": 5000,
                },
            )
            assert created.status_code == 201, created.text
            assert created.json()["service_id"] == str(service.id)

            # A different authenticated user must not be able to add a service location.
            app.dependency_overrides[get_current_user] = lambda: outsider
            forbidden = client.post(
                f"/api/v1/services/{service.id}/locations",
                params={"latitude": 35.7, "longitude": 51.4},
            )
            assert forbidden.status_code == 404

            app.dependency_overrides[get_current_user] = lambda: user
            found = client.get(
                "/api/v1/services/nearby",
                params={
                    "latitude": 35.7010,
                    "longitude": 51.4010,
                    "radius_km": 2,
                    "q": "نزدیک",
                },
            )
            assert found.status_code == 200, found.text
            payload = found.json()
            assert payload["total"] == 1
            assert payload["items"][0]["service_id"] == str(service.id)
            assert payload["items"][0]["distance_meters"] > 0
            assert payload["items"][0]["distance_meters"] < 200

            # Search radius cannot exceed the provider's configured 5 km coverage.
            outside_coverage = client.get(
                "/api/v1/services/nearby",
                params={
                    "latitude": 35.8000,
                    "longitude": 51.4000,
                    "radius_km": 100,
                },
            )
            assert outside_coverage.status_code == 200
            assert outside_coverage.json()["total"] == 0
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
        postgis_session.execute(
            text("DELETE FROM services WHERE provider_id = :provider_id"),
            {"provider_id": provider.id},
        )
        postgis_session.execute(
            text("DELETE FROM provider_profiles WHERE id = :provider_id"),
            {"provider_id": provider.id},
        )
        postgis_session.execute(
            text("DELETE FROM users WHERE id IN (:user_id, :outsider_id)"),
            {"user_id": user.id, "outsider_id": outsider.id},
        )
        postgis_session.execute(
            text("DELETE FROM categories WHERE id = :category_id"),
            {"category_id": category.id},
        )
        postgis_session.commit()
