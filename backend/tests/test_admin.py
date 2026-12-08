from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.db import Base, get_db
from app.main import app
from app.security import get_current_user


def test_admin_can_review_provider_and_non_admin_is_forbidden():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    admin = models.User(phone="+989120000101", role="admin")
    customer = models.User(phone="+989120000102")
    db.add_all([admin, customer])
    db.flush()
    profile = models.ProviderProfile(user_id=customer.id, headline="متخصص آزمایشی")
    db.add(profile)
    db.commit()
    db.refresh(profile)

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: customer
    try:
        with TestClient(app) as client:
            denied = client.get("/api/v1/admin/providers")
            assert denied.status_code == 403

            app.dependency_overrides[get_current_user] = lambda: admin
            queue = client.get("/api/v1/admin/providers")
            assert queue.status_code == 200
            assert queue.json()["items"][0]["id"] == str(profile.id)
            assert queue.json()["items"][0]["phone"] == customer.phone

            approved = client.patch(
                f"/api/v1/admin/providers/{profile.id}/verification",
                json={"verification_status": "approved"},
            )
            assert approved.status_code == 200
            assert approved.json()["is_verified"] is True
            assert approved.json()["verification_status"] == "approved"
            assert approved.json()["verification_reviewed_by_user_id"] == str(admin.id)
            assert client.get("/api/v1/admin/providers").json()["items"] == []
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_admin_review_rejects_invalid_decisions():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    db = session_factory()
    admin = models.User(phone="+989120000103", role="admin")
    db.add(admin)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.patch(
                f"/api/v1/admin/providers/{uuid4()}/verification",
                json={"verification_status": "pending"},
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
