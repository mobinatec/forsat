from pathlib import Path
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import CheckConstraint, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.core import settings
from app.db import Base, get_db
from app.main import app
from app.security import get_current_user


@pytest.fixture
def db_session():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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


def make_user(db_session, phone):
    user = models.User(phone=phone)
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def customer(db_session):
    return make_user(db_session, "+989120000001")


@pytest.fixture
def provider(db_session):
    user = make_user(db_session, "+989120000002")
    profile = models.ProviderProfile(
        user_id=user.id,
        is_verified=True,
        verification_status="approved",
        is_accepting_orders=True,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)
    return user, profile


@pytest.fixture
def category(db_session):
    item = models.Category(title="تعمیرات", slug="repairs")
    db_session.add(item)
    db_session.commit()
    db_session.refresh(item)
    return item


def authenticate_as(user):
    app.dependency_overrides[get_current_user] = lambda: user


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
    assert [item["slug"] for item in response.json()["items"]] == ["first", "second"]


def test_order_and_quote_tables_are_registered():
    assert "orders" in Base.metadata.tables
    assert "quotes" in Base.metadata.tables
    assert "customer_id" in Base.metadata.tables["orders"].columns
    assert "price_rial" in Base.metadata.tables["quotes"].columns


def test_order_and_quote_have_database_level_status_constraints():
    order_constraints = {c.name for c in Base.metadata.tables["orders"].constraints if isinstance(c, CheckConstraint)}
    quote_constraints = {c.name for c in Base.metadata.tables["quotes"].constraints if isinstance(c, CheckConstraint)}
    assert "ck_orders_status" in order_constraints
    assert "ck_quotes_status" in quote_constraints


def test_order_creation_requires_authentication(client, category):
    response = client.post("/api/v1/orders", json={"category_id": str(category.id), "title": "تعمیر شیر آب"})
    assert response.status_code == 401


def test_customer_can_create_and_list_order(client, customer, category):
    authenticate_as(customer)
    response = client.post("/api/v1/orders", json={
        "category_id": str(category.id), "title": "تعمیر شیر آب", "description": "نشتی دارد"
    })
    assert response.status_code == 201
    data = response.json()
    assert data["customer_id"] == str(customer.id)
    assert data["status"] == "open"
    listing = client.get("/api/v1/orders")
    assert listing.status_code == 200
    assert len(listing.json()) == 1


def test_provider_can_quote_and_customer_can_accept(client, db_session, customer, provider, category):
    provider_user, provider_profile = provider
    db_session.add(models.Service(provider_id=provider_profile.id, category_id=category.id, title="نصب کولر"))
    order = models.Order(customer_id=customer.id, category_id=category.id, title="نصب کولر", status="open")
    db_session.add(order)
    db_session.commit()
    db_session.refresh(order)

    authenticate_as(provider_user)
    quote_response = client.post(f"/api/v1/orders/{order.id}/quotes", json={
        "price_rial": 12500000, "message": "با ضمانت اجرا", "estimated_duration_hours": 3
    })
    assert quote_response.status_code == 201
    quote = quote_response.json()
    assert quote["price_rial"] == 12500000

    authenticate_as(customer)
    accepted = client.post(f"/api/v1/orders/{order.id}/quotes/{quote['id']}/accept")
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["agreed_price_rial"] == 12500000
    assert db_session.get(models.Quote, UUID(quote["id"])).status == "accepted"

    authenticate_as(provider_user)
    started = client.post(f"/api/v1/orders/{order.id}/start")
    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    completed = client.post(f"/api/v1/orders/{order.id}/complete")
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"


def test_provider_cannot_quote_twice(client, db_session, customer, provider, category):
    provider_user, provider_profile = provider
    db_session.add(models.Service(provider_id=provider_profile.id, category_id=category.id, title="خدمت"))
    order = models.Order(customer_id=customer.id, category_id=category.id, title="کار")
    db_session.add(order)
    db_session.commit()
    authenticate_as(provider_user)
    payload = {"price_rial": 1000}
    assert client.post(f"/api/v1/orders/{order.id}/quotes", json=payload).status_code == 201
    assert client.post(f"/api/v1/orders/{order.id}/quotes", json=payload).status_code == 409


def test_only_order_customer_can_accept_quote(client, db_session, customer, provider, category):
    _, _ = provider
    another_customer = make_user(db_session, "+989120000003")
    order = models.Order(customer_id=another_customer.id, category_id=category.id, title="کار")
    db_session.add(order)
    db_session.commit()
    authenticate_as(customer)
    response = client.post(f"/api/v1/orders/{order.id}/quotes/{uuid4()}/accept")
    assert response.status_code == 403



def test_customer_can_cancel_order_before_acceptance(client, db_session, customer, category):
    order = models.Order(customer_id=customer.id, category_id=category.id, title="کار قابل لغو")
    db_session.add(order)
    db_session.commit()
    authenticate_as(customer)
    response = client.post(f"/api/v1/orders/{order.id}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_provider_cannot_start_order_without_accepted_quote(client, db_session, customer, provider, category):
    provider_user, _ = provider
    order = models.Order(customer_id=customer.id, category_id=category.id, title="کار بدون پیشنهاد پذیرفته")
    db_session.add(order)
    db_session.commit()
    authenticate_as(provider_user)
    response = client.post(f"/api/v1/orders/{order.id}/start")
    assert response.status_code == 409


def test_otp_request_verify_and_bearer_authentication(client, db_session, category, monkeypatch):
    from app.core import settings
    monkeypatch.setattr(settings, "otp_debug_response", True)
    requested = client.post("/api/v1/auth/otp/request", json={"phone": "+989120000010"})
    assert requested.status_code == 200
    code = requested.json()["debug_code"]
    assert len(code) == 6

    verified = client.post("/api/v1/auth/otp/verify", json={
        "phone": "+989120000010",
        "code": code,
    })
    assert verified.status_code == 200
    token = verified.json()["access_token"]
    assert verified.json()["token_type"] == "bearer"

    created = client.post(
        "/api/v1/orders",
        headers={"Authorization": f"Bearer {token}"},
        json={"category_id": str(category.id), "title": "سرویس کولر"},
    )
    assert created.status_code == 201
    assert created.json()["customer_id"] == str(
        db_session.query(models.User).filter_by(phone="+989120000010").one().id
    )


def test_otp_request_uses_kavenegar_without_exposing_code(client, monkeypatch):
    from app import auth
    from app.core import settings

    sent = []
    monkeypatch.setattr(settings, "kavenegar_api_key", "test-api-key")
    monkeypatch.setattr(settings, "kavenegar_otp_template", "forsat_verify")
    monkeypatch.setattr(auth, "send_otp", lambda phone, code: sent.append((phone, code)))
    response = client.post("/api/v1/auth/otp/request", json={"phone": "+989120000020"})

    assert response.status_code == 200
    assert "debug_code" not in response.json()
    assert len(sent) == 1
    assert sent[0][0] == "+989120000020"
    assert len(sent[0][1]) == 6


def test_otp_request_deactivates_challenge_when_sms_fails(client, db_session, monkeypatch):
    from app import auth
    from app.core import settings
    from app.sms import SmsDeliveryError

    monkeypatch.setattr(settings, "kavenegar_api_key", "test-api-key")
    monkeypatch.setattr(settings, "kavenegar_otp_template", "forsat_verify")
    monkeypatch.setattr(
        auth, "send_otp",
        lambda phone, code: (_ for _ in ()).throw(SmsDeliveryError("provider unavailable")),
    )
    response = client.post("/api/v1/auth/otp/request", json={"phone": "+989120000021"})

    assert response.status_code == 502
    challenge = db_session.query(models.OtpChallenge).filter_by(phone="+989120000021").one()
    assert challenge.consumed_at is not None


def test_otp_cannot_be_reused(client, monkeypatch):
    from app.core import settings
    monkeypatch.setattr(settings, "otp_debug_response", True)
    phone = "+989120000011"
    requested = client.post("/api/v1/auth/otp/request", json={"phone": phone})
    code = requested.json()["debug_code"]
    assert client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": code}).status_code == 200
    assert client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": code}).status_code == 400


def test_invalid_otp_increments_attempt_count(client, db_session, monkeypatch):
    from app.core import settings
    monkeypatch.setattr(settings, "otp_debug_response", True)
    phone = "+989120000012"
    requested = client.post("/api/v1/auth/otp/request", json={"phone": phone})
    assert requested.status_code == 200
    wrong_code = "000000" if requested.json()["debug_code"] != "000000" else "111111"
    invalid = client.post("/api/v1/auth/otp/verify", json={"phone": phone, "code": wrong_code})
    assert invalid.status_code == 400
    challenge = db_session.query(models.OtpChallenge).filter_by(phone=phone).one()
    assert challenge.attempts == 1


def test_otp_request_rejects_non_e164_phone(client):
    response = client.post("/api/v1/auth/otp/request", json={"phone": "09120000000"})
    assert response.status_code == 422


def test_protected_order_api_requires_bearer_token(client):
    response = client.get("/api/v1/orders")
    assert response.status_code == 401


def test_provider_can_create_profile_and_service(client, db_session, provider, category):
    provider_user, _ = provider
    authenticate_as(provider_user)
    profile = client.get("/api/v1/providers/me")
    assert profile.status_code == 200
    created = client.post("/api/v1/services", json={
        "category_id": str(category.id),
        "title": "تعمیر پکیج",
        "pricing_mode": "quote",
    })
    assert created.status_code == 201
    assert created.json()["provider_id"] == str(db_session.query(models.ProviderProfile).one().id)


def test_user_can_onboard_as_provider(client, customer):
    authenticate_as(customer)
    response = client.post("/api/v1/providers/me", json={
        "headline": "تعمیرکار تأسیسات",
        "bio": "دارای سابقه کاری",
    })
    assert response.status_code == 201
    assert response.json()["user_id"] == str(customer.id)
    duplicate = client.post("/api/v1/providers/me", json={"headline": "تکراری"})
    assert duplicate.status_code == 409


def test_service_catalog_filters_and_paginates(client, db_session, provider, category):
    provider_user, profile = provider
    db_session.add_all([
        models.Service(
            provider_id=profile.id, category_id=category.id,
            title="تعمیر کولر", pricing_mode="quote",
        ),
        models.Service(
            provider_id=profile.id, category_id=category.id,
            title="سرویس پکیج", pricing_mode="fixed", base_price_rial=2500000,
        ),
        models.Service(
            provider_id=profile.id, category_id=category.id,
            title="غیرفعال", pricing_mode="quote", is_active=False,
        ),
    ])
    db_session.commit()
    response = client.get("/api/v1/services", params={"q": "کولر", "page": 1, "page_size": 5})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["title"] == "تعمیر کولر"

    # Search also matches the service's category, not just the first page's titles.
    category_match = client.get("/api/v1/services", params={"q": "تعمیرات", "page_size": 100})
    assert category_match.status_code == 200
    assert category_match.json()["total"] == 2

    # Short Persian queries are valid search terms.
    short_match = client.get("/api/v1/services", params={"q": "ت", "page_size": 100})
    assert short_match.status_code == 200
    assert short_match.json()["total"] == 2


def test_quote_service_rejects_base_price(client, provider, category):
    provider_user, _ = provider
    authenticate_as(provider_user)
    response = client.post("/api/v1/services", json={
        "category_id": str(category.id),
        "title": "خدمت توافقی",
        "pricing_mode": "quote",
        "base_price_rial": 500000,
    })
    assert response.status_code == 422


def test_nearby_services_requires_postgis_backend(client):
    response = client.get(
        "/api/v1/services/nearby",
        params={"latitude": 35.7, "longitude": 51.4},
    )
    assert response.status_code == 503
    assert "PostGIS" in response.json()["detail"]


def test_nearby_services_validates_coordinates_and_radius(client):
    invalid_coordinates = client.get(
        "/api/v1/services/nearby",
        params={"latitude": 95, "longitude": 51.4},
    )
    assert invalid_coordinates.status_code == 422

    invalid_radius = client.get(
        "/api/v1/services/nearby",
        params={"latitude": 35.7, "longitude": 51.4, "radius_km": 101},
    )
    assert invalid_radius.status_code == 422


def test_service_location_creation_requires_postgis(client, provider):
    provider_user, _ = provider
    authenticate_as(provider_user)
    response = client.post(
        f"/api/v1/services/{uuid4()}/locations",
        params={"latitude": 35.7, "longitude": 51.4},
    )
    assert response.status_code == 503



def test_provider_can_pause_and_reactivate_own_service(client, db_session, provider, category):
    provider_user, profile = provider
    service = models.Service(
        provider_id=profile.id, category_id=category.id,
        title="سرویس قابل توقف", pricing_mode="quote",
    )
    db_session.add(service)
    db_session.commit()
    authenticate_as(provider_user)

    paused = client.patch(
        f"/api/v1/services/{service.id}/status", json={"is_active": False}
    )
    assert paused.status_code == 200
    assert paused.json()["is_active"] is False
    assert client.get("/api/v1/services").json()["total"] == 0

    resumed = client.patch(
        f"/api/v1/services/{service.id}/status", json={"is_active": True}
    )
    assert resumed.status_code == 200
    assert resumed.json()["is_active"] is True
    assert client.get("/api/v1/services").json()["total"] == 1


def test_provider_cannot_change_another_providers_service(client, db_session, provider, category):
    _, owner_profile = provider
    other_user = make_user(db_session, "+989120000099")
    other_profile = models.ProviderProfile(user_id=other_user.id)
    db_session.add(other_profile)
    db_session.flush()
    service = models.Service(
        provider_id=owner_profile.id, category_id=category.id,
        title="خدمت متعلق به مالک دیگر", pricing_mode="quote",
    )
    db_session.add(service)
    db_session.commit()

    authenticate_as(other_user)
    response = client.patch(
        f"/api/v1/services/{service.id}/status", json={"is_active": False}
    )
    assert response.status_code == 403
    assert db_session.get(models.Service, service.id).is_active is True


def test_service_status_update_requires_authentication(client, db_session, provider, category):
    _, profile = provider
    service = models.Service(
        provider_id=profile.id, category_id=category.id,
        title="خدمت محافظت‌شده", pricing_mode="quote",
    )
    db_session.add(service)
    db_session.commit()
    response = client.patch(
        f"/api/v1/services/{service.id}/status", json={"is_active": False}
    )
    assert response.status_code == 401



def test_provider_can_pause_and_resume_accepting_new_orders(client, db_session, provider, category):
    provider_user, profile = provider
    service = models.Service(
        provider_id=profile.id, category_id=category.id,
        title="خدمت متخصص", pricing_mode="quote",
    )
    db_session.add(service)
    db_session.commit()
    authenticate_as(provider_user)

    paused = client.patch(
        "/api/v1/providers/me/availability",
        json={"is_accepting_orders": False},
    )
    assert paused.status_code == 200
    assert paused.json()["is_accepting_orders"] is False
    assert client.get("/api/v1/services").json()["total"] == 0

    resumed = client.patch(
        "/api/v1/providers/me/availability",
        json={"is_accepting_orders": True},
    )
    assert resumed.status_code == 200
    assert resumed.json()["is_accepting_orders"] is True
    assert client.get("/api/v1/services").json()["total"] == 1


def test_provider_availability_update_requires_authentication(client, provider):
    response = client.patch(
        "/api/v1/providers/me/availability",
        json={"is_accepting_orders": False},
    )
    assert response.status_code == 401


def test_non_provider_cannot_update_provider_availability(client, customer):
    authenticate_as(customer)
    response = client.patch(
        "/api/v1/providers/me/availability",
        json={"is_accepting_orders": False},
    )
    assert response.status_code == 404


def test_provider_can_upload_list_and_delete_own_portfolio_item(client, db_session, provider):
    provider_user, profile = provider
    authenticate_as(provider_user)
    response = client.post(
        "/api/v1/providers/me/portfolio",
        data={"title": "نمونه تعمیر", "category": "تعمیرات", "description": "شرح پروژه"},
        files={"file": ("sample.jpg", bytes([255, 216, 255]) + b"demo-image-data", "image/jpeg")},
    )
    assert response.status_code == 201
    item = response.json()
    assert item["media_type"] == "image"
    assert item["category"] == "تعمیرات"
    assert item["url"].startswith("/media/")
    listing = client.get("/api/v1/providers/me/portfolio")
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 1
    public = client.get(f"/api/v1/providers/{profile.id}/public")
    assert public.status_code == 200
    assert len(public.json()["portfolio"]) == 1
    deleted = client.delete(f"/api/v1/providers/me/portfolio/{item['id']}")
    assert deleted.status_code == 204
    assert client.get("/api/v1/providers/me/portfolio").json()["items"] == []


def test_portfolio_rejects_unsupported_media_and_other_provider_cannot_delete(client, db_session, provider):
    provider_user, _ = provider
    authenticate_as(provider_user)
    invalid = client.post(
        "/api/v1/providers/me/portfolio",
        data={"title": "فایل نامعتبر", "category": "سایر"},
        files={"file": ("bad.txt", b"not-an-image", "text/plain")},
    )
    assert invalid.status_code == 415
    valid = client.post(
        "/api/v1/providers/me/portfolio",
        data={"title": "پروژه تصویری", "category": "سایر"},
        files={"file": ("sample.jpg", bytes([255, 216, 255]) + b"valid-data", "image/jpeg")},
    )
    item_id = valid.json()["id"]
    other_user = make_user(db_session, "+989120000099")
    other_profile = models.ProviderProfile(user_id=other_user.id)
    db_session.add(other_profile)
    db_session.commit()
    authenticate_as(other_user)
    denied = client.delete(f"/api/v1/providers/me/portfolio/{item_id}")
    assert denied.status_code == 403


def test_customer_can_review_completed_order_once_and_public_profile_uses_verified_metrics(client, db_session, customer, provider, category):
    _, profile = provider
    order = models.Order(customer_id=customer.id, category_id=category.id, title='تعمیر تکمیل‌شده', status='completed')
    db_session.add(order)
    db_session.flush()
    db_session.add(models.Quote(order_id=order.id, provider_id=profile.id, price_rial=5000, status='accepted'))
    db_session.commit()
    authenticate_as(customer)
    payload = {'rating': 5, 'comment': 'کیفیت عالی و خوش‌قولی'}
    existing = client.get(f'/api/v1/orders/{order.id}/provider-review')
    assert existing.status_code == 200
    assert existing.json() is None
    created = client.post(f'/api/v1/orders/{order.id}/provider-review', json=payload)
    assert created.status_code == 201
    fetched = client.get(f'/api/v1/orders/{order.id}/provider-review')
    assert fetched.status_code == 200
    assert fetched.json()['rating'] == 5
    assert fetched.json()['comment'] == payload['comment']
    duplicate = client.post(f'/api/v1/orders/{order.id}/provider-review', json=payload)
    assert duplicate.status_code == 409
    public = client.get(f'/api/v1/providers/{profile.id}/public')
    assert public.status_code == 200
    assert public.json()['average_rating'] == 5.0
    assert public.json()['customer_satisfaction_percent'] == 100
    assert public.json()['review_count'] == 1


def test_reviews_require_completed_order_and_order_ownership(client, db_session, customer, provider, category):
    _, profile = provider
    order = models.Order(customer_id=customer.id, category_id=category.id, title='درخواست باز', status='open')
    db_session.add(order)
    db_session.flush()
    db_session.add(models.Quote(order_id=order.id, provider_id=profile.id, price_rial=3000, status='accepted'))
    other = make_user(db_session, '+989120000088')
    other_order = models.Order(customer_id=other.id, category_id=category.id, title='سفارش دیگر', status='completed')
    db_session.add(other_order)
    db_session.flush()
    db_session.add(models.Quote(order_id=other_order.id, provider_id=profile.id, price_rial=3000, status='accepted'))
    db_session.commit()
    authenticate_as(customer)
    payload = {'rating': 4, 'comment': 'خوب بود'}
    assert client.post(f'/api/v1/orders/{order.id}/provider-review', json=payload).status_code == 409
    assert client.post(f'/api/v1/orders/{other_order.id}/provider-review', json=payload).status_code == 403



def test_immediate_order_can_be_claimed_once_and_completed(client, db_session, customer, provider, category):
    provider_user, profile = provider
    db_session.add(models.Service(provider_id=profile.id, category_id=category.id, title="خدمت فوری"))
    db_session.add(models.ProviderLiveLocation(provider_id=profile.id, latitude=35.6892,
        longitude=51.3890, consented=True, expires_at=datetime.now(timezone.utc) + timedelta(minutes=3)))
    db_session.commit()
    authenticate_as(customer)
    created = client.post("/api/v1/orders", json={
        "category_id": str(category.id),
        "title": "رفع فوری نشتی آب",
        "request_mode": "immediate",
        "location_latitude": 35.6892,
        "location_longitude": 51.3890,
    })
    assert created.status_code == 201
    order_id = created.json()["id"]

    authenticate_as(provider_user)
    inbox = client.get("/api/v1/provider/orders/incoming")
    assert inbox.status_code == 200
    assert any(item["id"] == order_id for item in inbox.json())
    assigned = client.post(f"/api/v1/orders/{order_id}/accept")
    assert assigned.status_code == 200
    assert assigned.json()["status"] == "open"
    assert assigned.json()["assigned_provider_id"] == str(profile.id)
    assert client.post(f"/api/v1/orders/{order_id}/accept").status_code == 409
    assert client.post(f"/api/v1/orders/{order_id}/start").status_code == 409
    quote = client.post(f"/api/v1/orders/{order_id}/quotes", json={
        "price_rial": 950000, "message": "پس از بررسی نهایی، قیمت قطعی اعلام شد."
    })
    assert quote.status_code == 201

    authenticate_as(customer)
    approved = client.post(f"/api/v1/orders/{order_id}/quotes/{quote.json()['id']}/accept")
    assert approved.status_code == 200
    assert approved.json()["status"] == "accepted"
    assert approved.json()["agreed_price_rial"] == 950000

    authenticate_as(provider_user)
    assert client.post(f"/api/v1/orders/{order_id}/start").status_code == 200
    assert client.post(f"/api/v1/orders/{order_id}/complete").status_code == 200


def test_selected_specialist_order_is_private_to_that_provider(client, db_session, customer, provider, category):
    provider_user, profile = provider
    other_user = make_user(db_session, "+989120000099")
    other_profile = models.ProviderProfile(user_id=other_user.id)
    service = models.Service(provider_id=profile.id, category_id=category.id, title="سرویس اختصاصی")
    db_session.add_all([other_profile, service])
    db_session.commit()

    authenticate_as(customer)
    created = client.post("/api/v1/orders", json={
        "category_id": str(category.id),
        "service_id": str(service.id),
        "target_provider_id": str(profile.id),
        "request_mode": "selected",
        "title": "درخواست از متخصص منتخب",
    })
    assert created.status_code == 201

    authenticate_as(other_user)
    assert client.post(f"/api/v1/orders/{created.json()['id']}/accept").status_code == 403
    assert client.get("/api/v1/provider/orders/incoming").status_code == 403

    authenticate_as(provider_user)
    assert any(x["id"] == created.json()["id"] for x in client.get("/api/v1/provider/orders/incoming").json())
    assert client.post(f"/api/v1/orders/{created.json()['id']}/accept").status_code == 200


def test_scheduled_request_requires_time(client, customer, category):
    authenticate_as(customer)
    response = client.post("/api/v1/orders", json={
        "category_id": str(category.id), "title": "رزرو زمان‌دار", "request_mode": "scheduled"
    })
    assert response.status_code == 422
    missing_provider = client.post("/api/v1/orders", json={
        "category_id": str(category.id), "title": "رزرو بدون متخصص",
        "request_mode": "scheduled", "scheduled_at": "2030-01-01T10:00:00Z",
    })
    assert missing_provider.status_code == 422


def test_parent_category_browsing_includes_services_from_subcategories(client, db_session, provider, category):
    provider_user, profile = provider
    child = models.Category(title="لوله‌کشی", slug="plumbing", parent_id=category.id)
    db_session.add(child)
    db_session.flush()
    db_session.add(models.Service(provider_id=profile.id, category_id=child.id, title="رفع نشتی"))
    db_session.commit()
    response = client.get("/api/v1/services", params={"category_id": str(category.id)})
    assert response.status_code == 200
    assert [item["title"] for item in response.json()["items"]] == ["رفع نشتی"]



def test_marketplace_order_stays_open_for_multiple_provider_quotes(client, db_session, customer, provider, category):
    first_user, first_profile = provider
    second_user = make_user(db_session, "+989120000088")
    second_profile = models.ProviderProfile(
        user_id=second_user.id,
        is_verified=True,
        verification_status="approved",
        is_accepting_orders=True,
    )
    db_session.add_all([
        second_profile,
        models.Service(provider_id=first_profile.id, category_id=category.id, title="خدمت اول"),
    ])
    db_session.flush()
    db_session.add(models.Service(provider_id=second_profile.id, category_id=category.id, title="خدمت دوم"))
    order = models.Order(customer_id=customer.id, category_id=category.id, title="درخواست مقایسه متخصصان")
    db_session.add(order)
    db_session.commit()

    authenticate_as(first_user)
    first_quote = client.post(f"/api/v1/orders/{order.id}/quotes", json={"price_rial": 100000})
    assert first_quote.status_code == 201

    authenticate_as(second_user)
    inbox = client.get("/api/v1/provider/orders/incoming")
    assert any(item["id"] == str(order.id) for item in inbox.json())
    second_quote = client.post(f"/api/v1/orders/{order.id}/quotes", json={"price_rial": 120000})
    assert second_quote.status_code == 201


def test_provider_can_select_profession_and_link_catalog_service(client, db_session, provider, category):
    provider_user, profile = provider
    profession = models.Profession(category_id=category.id, title="لوله‌کش", slug="plumber")
    db_session.add(profession)
    db_session.commit()
    db_session.refresh(profession)
    catalog_service = models.CatalogService(
        profession_id=profession.id, title="رفع نشتی", slug="fix-leak"
    )
    db_session.add(catalog_service)
    profile.profession_id = profession.id
    profile.is_accepting_orders = True
    db_session.commit()

    authenticate_as(provider_user)
    response = client.post("/api/v1/services", json={
        "category_id": str(category.id),
        "catalog_service_id": str(catalog_service.id),
        "title": "رفع نشتی آب",
        "pricing_mode": "quote",
    })
    assert response.status_code == 201
    assert response.json()["catalog_service_id"] == str(catalog_service.id)


def test_provider_cannot_link_service_from_another_profession(client, db_session, provider, category):
    provider_user, profile = provider
    own_profession = models.Profession(category_id=category.id, title="برقکار", slug="electrician")
    other_profession = models.Profession(category_id=category.id, title="نقاش", slug="painter")
    db_session.add_all([own_profession, other_profession])
    db_session.commit()
    catalog_service = models.CatalogService(
        profession_id=other_profession.id, title="رنگ‌آمیزی", slug="paint-room"
    )
    profile.profession_id = own_profession.id
    profile.is_accepting_orders = True
    db_session.add(catalog_service)
    db_session.commit()

    authenticate_as(provider_user)
    response = client.post("/api/v1/services", json={
        "category_id": str(category.id),
        "catalog_service_id": str(catalog_service.id),
        "title": "رنگ‌آمیزی",
        "pricing_mode": "quote",
    })
    assert response.status_code == 422


def test_provider_onboarding_persists_selected_profession(client, db_session, tmp_path, monkeypatch):
    provider_user = make_user(db_session, "+989120000088")
    category = models.Category(title="تأسیسات", slug="plumbing")
    db_session.add(category)
    db_session.commit()
    profession = models.Profession(category_id=category.id, title="لوله‌کش", slug="plumber-onboard")
    db_session.add(profession)
    db_session.flush()
    monkeypatch.setattr(settings, "media_root", str(tmp_path / "media"))
    private_root = Path(settings.media_root).parent / "private_onboarding"
    private_root.mkdir(parents=True, exist_ok=True)
    documents = {"national_id": "c" * 32 + ".jpg", "selfie": "d" * 32 + ".png"}
    for file_name in documents.values():
        (private_root / file_name).write_bytes(b"test-image")
    db_session.add(models.ProviderOnboardingDraft(
        user_id=provider_user.id,
        current_step=4,
        data={
            "headline": "متخصص لوله‌کشی",
            "bio": "",
            "national_id": "1234567890",
            "address": "تهران، خیابان نمونه، پلاک ۱",
            "postal_code": "1234567890",
            "profession_id": str(profession.id),
            "documents": documents,
        },
    ))
    db_session.commit()

    authenticate_as(provider_user)
    saved = client.put("/api/v1/providers/me/onboarding", json={
        "current_step": 4,
        "data": {
            "headline": "متخصص لوله‌کشی",
            "documents": {"national_id": True, "selfie": True},
        },
    })
    assert saved.status_code == 200
    assert saved.json()["data"]["documents"] == documents

    response = client.post("/api/v1/providers/me/onboarding/submit")
    assert response.status_code == 201
    profile = db_session.query(models.ProviderProfile).filter_by(user_id=provider_user.id).one()
    assert profile.profession_id == profession.id



def test_existing_provider_can_select_canonical_profession(client, db_session, provider, category):
    provider_user, profile = provider
    profession = models.Profession(category_id=category.id, title="تعمیرکار", slug="repairer")
    db_session.add(profession)
    db_session.commit()
    authenticate_as(provider_user)
    response = client.patch("/api/v1/providers/me/profession", json={"profession_id": str(profession.id)})
    assert response.status_code == 200
    assert response.json()["profession_id"] == str(profession.id)
    assert db_session.get(models.ProviderProfile, profile.id).profession_id == profession.id


def test_provider_cannot_change_profession_while_linked_service_conflicts(client, db_session, provider, category):
    provider_user, profile = provider
    first = models.Profession(category_id=category.id, title="برقکار", slug="electrician")
    second = models.Profession(category_id=category.id, title="لوله‌کش", slug="plumber")
    db_session.add_all([first, second])
    db_session.flush()
    catalog = models.CatalogService(profession_id=first.id, title="تعمیر سیم‌کشی", slug="wiring-repair")
    db_session.add(catalog)
    db_session.flush()
    profile.profession_id = first.id
    db_session.add(models.Service(provider_id=profile.id, category_id=category.id, catalog_service_id=catalog.id, title="تعمیر سیم‌کشی"))
    db_session.commit()
    authenticate_as(provider_user)
    response = client.patch("/api/v1/providers/me/profession", json={"profession_id": str(second.id)})
    assert response.status_code == 409
    assert db_session.get(models.ProviderProfile, profile.id).profession_id == first.id


def test_unverified_provider_cannot_activate_or_receive_orders(client, db_session, category):
    user = make_user(db_session, "+989120000087")
    profile = models.ProviderProfile(user_id=user.id, is_accepting_orders=False)
    db_session.add(profile)
    db_session.commit()

    authenticate_as(user)
    availability = client.patch(
        "/api/v1/providers/me/availability",
        json={"is_accepting_orders": True},
    )
    assert availability.status_code == 403
    incoming = client.get("/api/v1/provider/orders/incoming")
    assert incoming.status_code == 403
    service = client.post("/api/v1/services", json={
        "category_id": str(category.id),
        "title": "خدمت متخصص تأییدنشده",
        "pricing_mode": "quote",
    })
    assert service.status_code == 403


def test_provider_can_list_and_delete_only_own_service_areas(client, db_session, provider):
    provider_user, profile = provider
    area = models.ProviderServiceArea(
        provider_id=profile.id,
        radius_meters=10000,
        center_latitude=35.7,
        center_longitude=51.4,
    )
    db_session.add(area)
    db_session.commit()
    area_id = area.id

    authenticate_as(provider_user)
    listed = client.get("/api/v1/providers/me/service-areas")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [str(area_id)]

    deleted = client.delete(f"/api/v1/providers/me/service-areas/{area_id}")
    assert deleted.status_code == 204
    assert db_session.get(models.ProviderServiceArea, area_id) is None


def test_provider_cannot_delete_another_providers_service_area(client, db_session, provider):
    _, owner_profile = provider
    area = models.ProviderServiceArea(
        provider_id=owner_profile.id,
        radius_meters=10000,
        center_latitude=35.7,
        center_longitude=51.4,
    )
    db_session.add(area)
    other_user = make_user(db_session, "+989120000099")
    db_session.add(models.ProviderProfile(user_id=other_user.id))
    db_session.commit()
    area_id = area.id

    authenticate_as(other_user)
    response = client.delete(f"/api/v1/providers/me/service-areas/{area_id}")
    assert response.status_code == 404
    assert db_session.get(models.ProviderServiceArea, area_id) is not None


def test_provider_order_matching_respects_configured_radius(client, db_session, customer, provider, category):
    provider_user, profile = provider
    db_session.add(models.Service(
        provider_id=profile.id, category_id=category.id, title="خدمت محدوده‌دار"
    ))
    db_session.add(models.ProviderLiveLocation(provider_id=profile.id, latitude=35.6892,
        longitude=51.3890, consented=True, expires_at=datetime.now(timezone.utc) + timedelta(minutes=3)))
    db_session.add(models.ProviderServiceArea(
        provider_id=profile.id,
        radius_meters=5000,
        center_latitude=35.6892,
        center_longitude=51.3890,
        is_active=True,
    ))
    nearby = models.Order(
        customer_id=customer.id,
        category_id=category.id,
        title="درخواست نزدیک",
        request_mode="immediate",
        location_latitude=35.6920,
        location_longitude=51.3900,
        status="open",
    )
    distant = models.Order(
        customer_id=customer.id,
        category_id=category.id,
        title="درخواست دور",
        request_mode="immediate",
        location_latitude=35.8000,
        location_longitude=51.5000,
        status="open",
    )
    db_session.add_all([nearby, distant])
    db_session.commit()

    authenticate_as(provider_user)
    inbox = client.get("/api/v1/provider/orders/incoming")
    assert inbox.status_code == 200
    visible_ids = {item["id"] for item in inbox.json()}
    assert str(nearby.id) in visible_ids
    assert str(distant.id) not in visible_ids
    assert client.post(f"/api/v1/orders/{distant.id}/accept").status_code == 403
    assert client.post(f"/api/v1/orders/{nearby.id}/accept").status_code == 200


def test_public_provider_directory_filters_by_profession_category_and_paginates(client, db_session, provider, category):
    provider_user, profile = provider
    profession = models.Profession(
        category_id=category.id, title="لوله‌کشی", slug="plumbing"
    )
    db_session.add(profession)
    db_session.flush()
    other_root = models.Category(title="خدمات منزل", slug="home-services")
    db_session.add(other_root)
    db_session.flush()
    other_category = models.Category(title="نظافت", slug="cleaning", parent_id=other_root.id)
    db_session.add(other_category)
    db_session.flush()
    other_profession = models.Profession(
        category_id=other_category.id, title="نظافت منزل", slug="home-cleaning"
    )
    db_session.add(other_profession)
    db_session.flush()
    carpet_service = models.CatalogService(
        profession_id=other_profession.id, title="شست‌وشوی فرش", slug="carpet-washing"
    )
    db_session.add(carpet_service)
    db_session.flush()
    other_user = make_user(db_session, "+989120000099")
    other_profile = models.ProviderProfile(
        user_id=other_user.id, profession_id=other_profession.id,
        is_verified=True, verification_status="approved", is_accepting_orders=False,
    )
    profile.profession_id = profession.id
    db_session.add(other_profile)
    db_session.flush()
    db_session.add(models.Service(
        provider_id=other_profile.id, category_id=other_category.id,
        catalog_service_id=carpet_service.id, title="شست‌وشوی فرش",
    ))
    cross_user = make_user(db_session, "+989120000097")
    cross_profile = models.ProviderProfile(
        user_id=cross_user.id, profession_id=profession.id,
        is_verified=True, verification_status="approved", is_accepting_orders=False,
    )
    db_session.add(cross_profile)
    db_session.flush()
    db_session.add(models.Service(
        provider_id=cross_profile.id, category_id=other_category.id,
        catalog_service_id=carpet_service.id, title="خدمت نظافت تکمیلی",
    ))
    db_session.commit()

    all_rows = client.get("/api/v1/providers?page=1&page_size=1")
    assert all_rows.status_code == 200
    assert all_rows.json()["total"] == 3
    assert len(all_rows.json()["items"]) == 1
    assert all_rows.json()["page"] == 1

    by_profession = client.get(f"/api/v1/providers?profession_id={profession.id}")
    assert by_profession.status_code == 200
    assert {row["id"] for row in by_profession.json()["items"]} == {str(profile.id), str(cross_profile.id)}
    assert next(row for row in by_profession.json()["items"] if row["id"] == str(profile.id))["profession"] == "لوله‌کشی"

    by_category = client.get(f"/api/v1/providers?category_id={other_category.id}")
    assert by_category.status_code == 200
    assert {row["id"] for row in by_category.json()["items"]} == {str(other_profile.id), str(cross_profile.id)}

    by_root_category = client.get(f"/api/v1/providers?category_id={other_root.id}")
    assert by_root_category.status_code == 200
    assert {row["id"] for row in by_root_category.json()["items"]} == {str(other_profile.id), str(cross_profile.id)}

    root_professions = client.get(f"/api/v1/professions?category_id={other_root.id}")
    assert root_professions.status_code == 200
    assert [row["id"] for row in root_professions.json()["items"]] == [str(other_profession.id)]

    by_catalog_service = client.get(f"/api/v1/providers?catalog_service_id={carpet_service.id}")
    assert by_catalog_service.status_code == 200
    assert {row["id"] for row in by_catalog_service.json()["items"]} == {str(other_profile.id), str(cross_profile.id)}
    by_service_search = client.get("/api/v1/providers?q=شست‌وشوی%20فرش")
    assert by_service_search.status_code == 200
    assert {row["id"] for row in by_service_search.json()["items"]} == {str(other_profile.id), str(cross_profile.id)}

    by_service_profession = client.get(f"/api/v1/providers?profession_id={other_profession.id}")
    assert by_service_profession.status_code == 200
    assert {row["id"] for row in by_service_profession.json()["items"]} == {str(other_profile.id), str(cross_profile.id)}

    high_rating = client.get("/api/v1/providers?min_rating=4")
    assert high_rating.status_code == 200
    assert high_rating.json()["total"] == 0


def test_provider_can_upload_and_publish_profile_avatar(client, provider):
    provider_user, profile = provider
    authenticate_as(provider_user)
    response = client.post(
        "/api/v1/providers/me/avatar",
        files={"file": ("avatar.png", bytes([137, 80, 78, 71, 13, 10, 26, 10]) + b"test-image", "image/png")},
    )
    assert response.status_code == 200
    assert response.json()["avatar_url"].startswith("/media/")
    public = client.get(f"/api/v1/providers/{profile.id}/public")
    assert public.status_code == 200
    assert public.json()["avatar_url"] == response.json()["avatar_url"]


def test_public_provider_directory_rejects_invalid_filters(client):
    assert client.get("/api/v1/providers?min_rating=6").status_code == 422
    assert client.get("/api/v1/providers?sort=unknown").status_code == 422
    assert client.get("/api/v1/providers?page_size=100").status_code == 422


def test_development_login_creates_user_without_otp(client, db_session, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "dev_auth_enabled", True)
    response = client.post("/api/v1/auth/dev-login", json={"phone": "+989120000099"})
    assert response.status_code == 200
    assert response.json()["access_token"]
    user = db_session.query(models.User).filter_by(phone="+989120000099").one()
    assert user.role == "customer"
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    assert client.get("/api/v1/orders", headers=headers).status_code == 200


def test_development_login_is_disabled_in_production(client, monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "dev_auth_enabled", True)
    response = client.post("/api/v1/auth/dev-login", json={"phone": "+989120000098"})
    assert response.status_code == 404
    assert client.get("/api/v1/auth/mode").json()["dev_login_enabled"] is False


def test_immediate_order_can_be_claimed_quoted_and_completed(client, db_session, customer, provider, category):
    provider_user, profile = provider
    db_session.add(models.Service(provider_id=profile.id, category_id=category.id, title="تعمیر فوری"))
    db_session.add(models.ProviderLiveLocation(provider_id=profile.id, latitude=35.7,
        longitude=51.4, consented=True, expires_at=datetime.now(timezone.utc) + timedelta(minutes=3)))
    order = models.Order(
        customer_id=customer.id,
        category_id=category.id,
        title="تعمیر فوری",
        request_mode="immediate",
        location_latitude=35.7,
        location_longitude=51.4,
        status="open",
    )
    db_session.add(order)
    db_session.commit()
    db_session.refresh(order)

    authenticate_as(provider_user)
    incoming = client.get("/api/v1/provider/orders/incoming")
    assert incoming.status_code == 200
    assert any(item["id"] == str(order.id) for item in incoming.json())
    claimed = client.post(f"/api/v1/orders/{order.id}/accept")
    assert claimed.status_code == 200
    assert claimed.json()["assigned_provider_id"] == str(profile.id)
    quote_response = client.post(f"/api/v1/orders/{order.id}/quotes", json={"price_rial": 24000000})
    assert quote_response.status_code == 201

    authenticate_as(customer)
    customer_orders = client.get("/api/v1/orders")
    assert customer_orders.status_code == 200
    assigned = next(item["assigned_provider"] for item in customer_orders.json() if item["id"] == str(order.id))
    assert assigned["id"] == str(profile.id)
    assert assigned["code"] == str(profile.id).replace("-", "")[:8].upper()
    assert assigned["display_name"] == (provider_user.full_name or "متخصص فرصت")
    quotes = client.get(f"/api/v1/orders/{order.id}/quotes")
    assert quotes.status_code == 200
    quote = quotes.json()[0]
    accepted = client.post(f"/api/v1/orders/{order.id}/quotes/{quote['id']}/accept")
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["agreed_price_rial"] == 24000000

    authenticate_as(provider_user)
    assert client.post(f"/api/v1/orders/{order.id}/start").json()["status"] == "in_progress"
    assert client.post(f"/api/v1/orders/{order.id}/complete").json()["status"] == "completed"


def test_sandbox_wallet_topup_is_idempotent_and_private(client, db_session, customer, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "payments_sandbox_enabled", True)
    authenticate_as(customer)
    payload = {"amount_rial": 5000000, "idempotency_key": "wallet-topup-0001"}
    first = client.post("/api/v1/wallet/sandbox/topups", json=payload)
    replay = client.post("/api/v1/wallet/sandbox/topups", json=payload)
    assert first.status_code == 201
    assert first.json()["wallet"]["available_balance_rial"] == 5000000
    assert replay.json()["replayed"] is True
    assert db_session.query(models.WalletTransaction).filter_by(user_id=customer.id).count() == 1
    other = make_user(db_session, "+989120000088")
    authenticate_as(other)
    assert client.get("/api/v1/wallet").json()["available_balance_rial"] == 0


def test_sandbox_gateway_failure_and_success_escrow_release(client, db_session, customer, provider, category, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "payments_sandbox_enabled", True)
    monkeypatch.setattr(settings, "payments_require_checkout", True)
    provider_user, profile = provider
    db_session.add(models.Service(provider_id=profile.id, category_id=category.id, title="خدمت آزمایشی"))
    order = models.Order(
        customer_id=customer.id, category_id=category.id, title="سفارش دارای پرداخت",
        status="accepted", assigned_provider_id=profile.id, agreed_price_rial=2400000,
    )
    db_session.add(order)
    db_session.commit()
    authenticate_as(provider_user)
    blocked = client.post(f"/api/v1/orders/{order.id}/start")
    assert blocked.status_code == 402

    authenticate_as(customer)
    failed_intent = client.post("/api/v1/payments/sandbox/intents", json={
        "order_id": str(order.id), "payment_method": "sandbox_card", "idempotency_key": "gateway-fail-0001",
    })
    assert failed_intent.status_code == 201
    failed = client.post(f"/api/v1/payments/sandbox/intents/{failed_intent.json()['id']}/confirm", json={"outcome": "failure"})
    assert failed.json()["status"] == "failed"
    assert client.get("/api/v1/wallet").json()["held_balance_rial"] == 0

    successful_payload = {
        "order_id": str(order.id), "payment_method": "sandbox_card", "idempotency_key": "gateway-success-01",
    }
    successful_intent = client.post("/api/v1/payments/sandbox/intents", json=successful_payload)
    replayed_intent = client.post("/api/v1/payments/sandbox/intents", json=successful_payload)
    assert replayed_intent.json()["replayed"] is True
    duplicate_charge = client.post("/api/v1/payments/sandbox/intents", json={
        "order_id": str(order.id), "payment_method": "sandbox_card", "idempotency_key": "gateway-success-02",
    })
    assert duplicate_charge.status_code == 409
    success = client.post(f"/api/v1/payments/sandbox/intents/{successful_intent.json()['id']}/confirm", json={"outcome": "success"})
    assert success.json()["status"] == "succeeded"
    assert success.json()["gateway_reference"].startswith("FS-SANDBOX-")
    assert success.json()["wallet"]["held_balance_rial"] == 2400000

    authenticate_as(provider_user)
    started = client.post(f"/api/v1/orders/{order.id}/start")
    assert started.status_code == 200
    completed = client.post(f"/api/v1/orders/{order.id}/complete")
    assert completed.status_code == 200
    provider_wallet = client.get("/api/v1/wallet").json()
    assert provider_wallet["available_balance_rial"] == 2400000
    assert provider_wallet["held_balance_rial"] == 0

    authenticate_as(customer)
    customer_wallet = client.get("/api/v1/wallet").json()
    assert customer_wallet["held_balance_rial"] == 0
    assert customer_wallet["available_balance_rial"] == 0


def test_sandbox_wallet_checkout_insufficient_balance_and_refund(client, db_session, customer, provider, category, monkeypatch):
    monkeypatch.setattr(settings, "environment", "test")
    monkeypatch.setattr(settings, "payments_sandbox_enabled", True)
    provider_user, profile = provider
    order = models.Order(customer_id=customer.id, category_id=category.id, title="بازپرداخت آزمایشی",
                         status="accepted", assigned_provider_id=profile.id, agreed_price_rial=700000)
    db_session.add(order)
    db_session.commit()
    authenticate_as(customer)
    client.post("/api/v1/wallet/sandbox/topups", json={"amount_rial": 200000, "idempotency_key": "small-topup-001"})
    intent = client.post("/api/v1/payments/sandbox/intents", json={
        "order_id": str(order.id), "payment_method": "wallet", "idempotency_key": "wallet-checkout-001",
    }).json()
    insufficient = client.post(f"/api/v1/payments/sandbox/intents/{intent['id']}/confirm", json={"outcome": "success"})
    assert insufficient.status_code == 402
    assert client.get("/api/v1/wallet").json()["available_balance_rial"] == 200000

    client.post("/api/v1/wallet/sandbox/topups", json={"amount_rial": 800000, "idempotency_key": "large-topup-001"})
    paid = client.post(f"/api/v1/payments/sandbox/intents/{intent['id']}/confirm", json={"outcome": "success"})
    assert paid.json()["wallet"]["held_balance_rial"] == 700000
    refunded = client.post(f"/api/v1/payments/sandbox/intents/{intent['id']}/refund")
    assert refunded.json()["status"] == "refunded"
    wallet = client.get("/api/v1/wallet").json()
    assert wallet["available_balance_rial"] == 1000000
    assert wallet["held_balance_rial"] == 0


def test_call_invitation_and_webrtc_signaling_are_private_to_order_participants(client, db_session, customer, provider, category):
    provider_user, profile = provider
    order = models.Order(customer_id=customer.id, category_id=category.id, title="تماس هماهنگی",
                         status="accepted", assigned_provider_id=profile.id, agreed_price_rial=1000)
    db_session.add(order)
    db_session.commit()

    authenticate_as(customer)
    created = client.post("/api/v1/calls", json={"order_id": str(order.id)})
    assert created.status_code == 201
    call_id = created.json()["id"]
    assert created.json()["status"] == "ringing"

    authenticate_as(provider_user)
    incoming = client.get("/api/v1/calls/incoming")
    assert incoming.status_code == 200
    assert incoming.json()["items"][0]["id"] == call_id
    accepted = client.post(f"/api/v1/calls/{call_id}/respond", json={"decision": "accept"})
    assert accepted.json()["status"] == "accepted"

    authenticate_as(customer)
    offer = client.post(f"/api/v1/calls/{call_id}/signal", json={"kind": "offer", "payload": {"sdp": "v=0\\r\\no=test"}})
    assert offer.status_code == 200
    assert offer.json()["offer_sdp"] is None

    authenticate_as(provider_user)
    answer = client.post(f"/api/v1/calls/{call_id}/signal", json={"kind": "answer", "payload": {"sdp": "v=0\\r\\na=answer"}})
    assert answer.status_code == 200
    stranger = make_user(db_session, "+989120000077")
    authenticate_as(stranger)
    assert client.get(f"/api/v1/calls/{call_id}").status_code == 403


def test_customer_can_redeem_loyalty_points_for_private_coupon(client, db_session, customer):
    account = models.LoyaltyAccount(customer_id=customer.id, points_balance=500, lifetime_points=900, tier="silver")
    db_session.add(account)
    db_session.commit()
    authenticate_as(customer)

    redeemed = client.post("/api/v1/loyalty/redeem")
    assert redeemed.status_code == 200
    voucher = redeemed.json()
    assert voucher["discount_toman"] == 50000
    assert voucher["points_spent"] == 500
    assert db_session.get(models.LoyaltyAccount, account.id).points_balance == 0

    valid = client.get("/api/v1/promotions/validate", params={
        "code": voucher["code"], "order_amount_rial": 1_000_000,
    })
    assert valid.status_code == 200
    assert valid.json()["discount_rial"] == 500_000

    other = make_user(db_session, "+989120000077")
    authenticate_as(other)
    denied = client.get("/api/v1/promotions/validate", params={
        "code": voucher["code"], "order_amount_rial": 1_000_000,
    })
    assert denied.status_code == 422
