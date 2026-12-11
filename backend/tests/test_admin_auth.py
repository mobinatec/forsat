from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import bcrypt
import pyotp
from cryptography.fernet import Fernet

from app import models
from app.core import settings
from app.db import Base, get_db
from app.main import app
from app.security import hash_otp


def test_admin_email_password_login_and_customer_otp_route_is_separate(monkeypatch):
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    admin = models.User(phone=None, role="admin")
    db.add(admin)
    db.flush()
    db.add(models.AdminAccount(user_id=admin.id, email="babaairport@yahoo.com",
        password_hash=bcrypt.hashpw(b"Correct-Horse-Battery-42!", bcrypt.gensalt()).decode()))
    db.commit()
    stored_account = db.query(models.AdminAccount).one()
    assert stored_account.is_active is True
    assert bcrypt.checkpw(b"Correct-Horse-Battery-42!", stored_account.password_hash.encode("utf-8"))

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(settings, "admin_bootstrap_password", "")
    monkeypatch.setattr(settings, "admin_totp_encryption_key", Fernet.generate_key().decode("ascii"))
    try:
        with TestClient(app) as client:
            bad = client.post("/api/v1/admin-auth/login", json={"email": "babaairport@yahoo.com", "password": "wrong-password"})
            assert bad.status_code == 401
            good = client.post("/api/v1/admin-auth/login", json={"email": "BABAAIRPORT@yahoo.com", "password": "Correct-Horse-Battery-42!"})
            assert good.status_code == 200, good.json()
            assert good.json()["mfa_setup_required"] is True
            setup = client.post("/api/v1/admin-auth/mfa/setup", json={"token": good.json()["setup_token"]})
            assert setup.status_code == 200
            secret = setup.json()["secret"]
            activated = client.post("/api/v1/admin-auth/mfa/setup/verify", json={"token": good.json()["setup_token"], "code": pyotp.TOTP(secret).now()})
            assert activated.status_code == 200
            headers = {"Authorization": "Bearer " + activated.json()["access_token"]}
            assert client.get("/api/v1/admin/overview", headers=headers).status_code == 200
            next_login = client.post("/api/v1/admin-auth/login", json={"email": "babaairport@yahoo.com", "password": "Correct-Horse-Battery-42!"})
            assert next_login.status_code == 200 and next_login.json()["mfa_required"] is True
            rejected = client.post("/api/v1/admin-auth/mfa/verify", json={"token": next_login.json()["challenge_token"], "code": "000000"})
            assert rejected.status_code == 401
            next_step = int(datetime.now(timezone.utc).timestamp() // 30) + 1
            login_code = pyotp.TOTP(secret).at(next_step * 30)
            verified = client.post("/api/v1/admin-auth/mfa/verify", json={"token": next_login.json()["challenge_token"], "code": login_code})
            assert verified.status_code == 200 and verified.json()["access_token"]
            replayed = client.post("/api/v1/admin-auth/mfa/verify", json={"token": next_login.json()["challenge_token"], "code": login_code})
            assert replayed.status_code == 401
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_bootstrap_admin_is_created_only_with_configured_secret(monkeypatch):
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(settings, "admin_login_email", "babaairport@yahoo.com")
    monkeypatch.setattr(settings, "admin_bootstrap_password", "A-Long-Secret-Password-2026!")
    monkeypatch.setattr(settings, "admin_totp_encryption_key", Fernet.generate_key().decode("ascii"))
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/admin-auth/login", json={"email": "babaairport@yahoo.com", "password": "A-Long-Secret-Password-2026!"})
            assert response.status_code == 200
            assert response.json()["mfa_setup_required"] is True
            assert db.query(models.AdminAccount).count() == 1
            setup = client.post("/api/v1/admin-auth/mfa/setup", json={"token": response.json()["setup_token"]})
            assert setup.status_code == 200
            verified = client.post("/api/v1/admin-auth/mfa/setup/verify", json={"token": response.json()["setup_token"], "code": pyotp.TOTP(setup.json()["secret"]).now()})
            assert verified.status_code == 200 and verified.json()["access_token"]
            user = db.query(models.User).one()
            assert user.phone is None and user.role == "admin"
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_demo_admin_login_can_skip_mfa_when_disabled(monkeypatch):
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(settings, "admin_login_email", "demo@example.com")
    monkeypatch.setattr(settings, "admin_bootstrap_password", "Demo-Password-2026!")
    monkeypatch.setattr(settings, "admin_mfa_enabled", False)
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/admin-auth/login", json={
                "email": "demo@example.com",
                "password": "Demo-Password-2026!"
            })
            assert response.status_code == 200, response.json()
            assert response.json().get("access_token")
            assert "mfa_setup_required" not in response.json()
            assert "mfa_required" not in response.json()
            headers = {"Authorization": "Bearer " + response.json()["access_token"]}
            assert client.get("/api/v1/admin/overview", headers=headers).status_code == 200
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_otp_cannot_authenticate_existing_admin():
    from datetime import datetime, timedelta, timezone

    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    admin = models.User(phone="+989120009999", role="admin")
    db.add(admin)
    db.flush()
    db.add(models.OtpChallenge(phone=admin.phone, code_hash=hash_otp(admin.phone, "123456"),
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=2)))
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            request_response = client.post("/api/v1/auth/otp/request", json={"phone": admin.phone})
            assert request_response.status_code == 403
            response = client.post("/api/v1/auth/otp/verify", json={"phone": admin.phone, "code": "123456"})
            assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
