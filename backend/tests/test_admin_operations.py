from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.main import app
from app.security import get_current_user


def test_admin_operational_actions_persist_and_are_audited():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    admin = models.User(phone="+989120009901", role="admin")
    customer = models.User(phone="+989120009902", role="customer")
    db.add_all([admin, customer])
    db.flush()
    category = models.Category(title="تعمیرات", slug="ops-test")
    db.add(category)
    db.flush()
    order = models.Order(customer_id=customer.id, category_id=category.id, title="تعمیر آزمایشی", status="open")
    db.add(order)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            changed = client.patch(f"/api/v1/admin/customers/{customer.id}/status",
                                   json={"is_active": False, "reason": "تعلیق بنا بر درخواست پشتیبانی"})
            assert changed.status_code == 200
            assert changed.json()["is_active"] is False

            pricing = {"commission_percent": 9.5, "default_pricing_mode": "quote",
                       "dispatch_fee_rial": 250000, "urgent_multiplier": 1.5}
            saved = client.put("/api/v1/admin/pricing", json=pricing)
            assert saved.status_code == 200
            assert saved.json()["commission_percent"] == 9.5
            assert client.get("/api/v1/admin/pricing").json() == pricing

            action = client.patch(f"/api/v1/admin/orders/{order.id}/status",
                                  json={"status": "disputed", "reason": "درخواست بررسی اختلاف"})
            assert action.status_code == 200
            assert action.json()["status"] == "disputed"
            assert client.get("/api/v1/admin/audit-logs").json()["items"]
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_non_admin_cannot_change_platform_settings():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    customer = models.User(phone="+989120009903", role="customer")
    db.add(customer)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: customer
    try:
        with TestClient(app) as client:
            response = client.put("/api/v1/admin/pricing", json={
                "commission_percent": 10, "default_pricing_mode": "mixed",
                "dispatch_fee_rial": 0, "urgent_multiplier": 1
            })
            assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
