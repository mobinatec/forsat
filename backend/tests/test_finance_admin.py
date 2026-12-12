from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.main import app
from app.security import get_current_user


def test_admin_finance_overview_and_wallet_freeze():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    admin = models.User(phone=None, full_name="مدیر", role="admin", is_active=True)
    customer = models.User(phone="+989120000009", full_name="مشتری آزمایشی", role="customer")
    db.add_all([admin, customer])
    db.flush()
    wallet = models.WalletAccount(user_id=customer.id, available_balance_rial=250000, held_balance_rial=50000)
    db.add(wallet)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            overview = client.get("/api/v1/admin/finance/overview")
            assert overview.status_code == 200
            assert overview.json()["wallet_count"] == 1
            assert overview.json()["available_balance_rial"] == 250000
            assert overview.json()["held_balance_rial"] == 50000
            listing = client.get("/api/v1/admin/finance/wallets?q=مشتری")
            assert listing.status_code == 200
            assert listing.json()["total"] == 1
            frozen = client.patch(f"/api/v1/admin/finance/wallets/{customer.id}/freeze", json={
                "is_frozen": True, "reason": "بررسی مغایرت مالی توسط مدیریت"
            })
            assert frozen.status_code == 200
            assert frozen.json()["is_frozen"] is True
            assert db.query(models.FinanceAdminEvent).count() == 1
            assert db.get(models.WalletAccount, wallet.id).is_frozen is True
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
