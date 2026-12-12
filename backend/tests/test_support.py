from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.admin_operations import AdminAuditLog
from app.db import Base, get_db
from app.main import app
from app.security import get_current_user


def test_support_case_is_private_to_its_creator_and_admin_can_resolve():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    customer = models.User(phone="+989120000501", role="customer")
    provider_user = models.User(phone="+989120000502", role="provider")
    other_customer = models.User(phone="+989120000503", role="customer")
    admin = models.User(phone="+989120000504", role="admin")
    db.add_all([customer, provider_user, other_customer, admin])
    db.flush()
    provider = models.ProviderProfile(
        user_id=provider_user.id,
        is_verified=True,
        verification_status="approved",
        is_accepting_orders=True,
    )
    category = models.Category(title="پشتیبانی", slug="support-test")
    db.add_all([provider, category])
    db.flush()
    order = models.Order(
        customer_id=customer.id,
        category_id=category.id,
        assigned_provider_id=provider.id,
        title="سفارش نیازمند پیگیری",
    )
    db.add(order)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: customer
    try:
        with TestClient(app) as client:
            created = client.post("/api/v1/support/cases", json={
                "subject": "پیگیری سفارش",
                "message": "متخصص هنوز با من تماس نگرفته است.",
                "category": "order",
                "order_id": str(order.id),
            })
            assert created.status_code == 201, created.text
            case_id = created.json()["id"]
            assert created.json()["status"] == "open"
            assert len(created.json()["messages"]) == 1

            app.dependency_overrides[get_current_user] = lambda: other_customer
            assert client.get(f"/api/v1/support/cases/{case_id}").status_code == 404
            assert client.post(f"/api/v1/support/cases/{case_id}/messages", json={"body": "پیام غیرمجاز"}).status_code == 404
            assert client.post("/api/v1/support/cases", json={
                "subject": "دسترسی غیرمجاز",
                "message": "این سفارش متعلق به من نیست.",
                "order_id": str(order.id),
            }).status_code == 403
            assert client.get("/api/v1/admin/support/cases").status_code == 403

            app.dependency_overrides[get_current_user] = lambda: admin
            admin_case = client.get(f"/api/v1/admin/support/cases/{case_id}")
            assert admin_case.status_code == 200
            assert admin_case.json()["created_by_user_id"] == str(customer.id)
            reply = client.post(f"/api/v1/admin/support/cases/{case_id}/messages", json={"body": "پرونده بررسی می‌شود."})
            assert reply.status_code == 201

            resolved = client.patch(f"/api/v1/admin/support/cases/{case_id}", json={
                "status": "resolved",
                "priority": "high",
                "reason": "پیگیری و پاسخ به درخواست مشتری",
            })
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "resolved"
            assert resolved.json()["priority"] == "high"
            assert db.query(AdminAuditLog).filter_by(action="support.case_updated").count() == 1

            app.dependency_overrides[get_current_user] = lambda: customer
            detail = client.get(f"/api/v1/support/cases/{case_id}")
            assert detail.status_code == 200
            assert len(detail.json()["messages"]) == 2
            reopened = client.post(f"/api/v1/support/cases/{case_id}/messages", json={"body": "مشکل هنوز برطرف نشده است."})
            assert reopened.status_code == 201
            assert client.get(f"/api/v1/support/cases/{case_id}").json()["status"] == "in_progress"
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_provider_can_open_support_case_for_an_order_they_quoted():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    customer = models.User(phone="+989120000511", role="customer")
    provider_user = models.User(phone="+989120000512", role="provider")
    db.add_all([customer, provider_user])
    db.flush()
    provider = models.ProviderProfile(
        user_id=provider_user.id,
        is_verified=True,
        verification_status="approved",
        is_accepting_orders=True,
    )
    category = models.Category(title="پشتیبانی متخصص", slug="support-provider-test")
    db.add_all([provider, category])
    db.flush()
    order = models.Order(customer_id=customer.id, category_id=category.id, title="سفارش پیشنهادی")
    db.add(order)
    db.flush()
    db.add(models.Quote(order_id=order.id, provider_id=provider.id, price_rial=100000))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: provider_user
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/support/cases", json={
                "subject": "ابهام درباره سفارش",
                "message": "برای هماهنگی اجرای این سفارش به راهنمایی نیاز دارم.",
                "order_id": str(order.id),
            })
            assert response.status_code == 201, response.text
            assert response.json()["created_by_user_id"] == str(provider_user.id)
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
