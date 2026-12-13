from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.core import settings
from app.db import Base, get_db
from app.main import app
from app.security import get_current_user


def test_admin_can_review_provider_and_non_admin_is_forbidden(tmp_path, monkeypatch):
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
    monkeypatch.setattr(settings, "media_root", str(tmp_path / "media"))

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: customer
    try:
        with TestClient(app) as client:
            denied = client.get("/api/v1/admin/providers")
            assert denied.status_code == 403
            denied_document = client.get(f"/api/v1/admin/providers/{profile.id}/documents/national_id")
            assert denied_document.status_code == 403

            app.dependency_overrides[get_current_user] = lambda: admin
            queue = client.get("/api/v1/admin/providers")
            assert queue.status_code == 200
            assert queue.json()["items"][0]["id"] == str(profile.id)
            assert queue.json()["items"][0]["phone"] == customer.phone
            assert queue.json()["items"][0]["documents"] == {"national_id": False, "selfie": False}

            missing_documents = client.patch(
                f"/api/v1/admin/providers/{profile.id}/verification",
                json={"verification_status": "approved"},
            )
            assert missing_documents.status_code == 409

            file_names = {"national_id": "a" * 32 + ".jpg", "selfie": "b" * 32 + ".png"}
            private_root = Path(settings.media_root).parent / "private_onboarding"
            private_root.mkdir(parents=True, exist_ok=True)
            (private_root / file_names["national_id"]).write_bytes(b"private-national-id")
            (private_root / file_names["selfie"]).write_bytes(b"private-selfie")
            db.add(models.ProviderOnboardingDraft(
                user_id=customer.id,
                current_step=5,
                status="submitted",
                data={"documents": file_names},
            ))
            db.commit()

            queue = client.get("/api/v1/admin/providers")
            assert queue.json()["items"][0]["documents"] == {"national_id": True, "selfie": True}
            document = client.get(f"/api/v1/admin/providers/{profile.id}/documents/national_id")
            assert document.status_code == 200
            assert document.content == b"private-national-id"
            assert document.headers["cache-control"] == "no-store"

            approved = client.patch(
                f"/api/v1/admin/providers/{profile.id}/verification",
                json={"verification_status": "approved"},
            )
            assert approved.status_code == 200
            assert approved.json()["is_verified"] is True
            assert approved.json()["verification_status"] == "approved"
            assert approved.json()["verification_reviewed_by_user_id"] == str(admin.id)
            assert client.get("/api/v1/admin/providers?verification_status=pending").json()["items"] == []
            all_providers = client.get("/api/v1/admin/providers?verification_status=all")
            assert all_providers.status_code == 200
            assert [item["id"] for item in all_providers.json()["items"]] == [str(profile.id)]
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



def test_admin_can_view_real_orders_and_customer_cannot():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    admin = models.User(phone="+989120000201", role="admin")
    customer = models.User(phone="+989120000202")
    db.add_all([admin, customer])
    db.flush()
    category = models.Category(title="تعمیرات", slug="admin-orders")
    db.add(category)
    db.flush()
    order = models.Order(
        customer_id=customer.id, category_id=category.id, title="رفع نشتی",
        request_mode="immediate", location_latitude=35.7, location_longitude=51.4,
    )
    db.add(order)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            app.dependency_overrides[get_current_user] = lambda: customer
            assert client.get("/api/v1/admin/orders").status_code == 403
            app.dependency_overrides[get_current_user] = lambda: admin
            response = client.get("/api/v1/admin/orders")
            assert response.status_code == 200
            assert response.json()["items"][0]["title"] == "رفع نشتی"
            assert response.json()["items"][0]["request_mode"] == "immediate"
            assert response.json()["items"][0]["location_latitude"] == 35.7
            overview = client.get("/api/v1/admin/overview")
            assert overview.status_code == 200
            assert overview.json()["orders_total"] == 1
            assert overview.json()["orders_open"] == 1
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_catalog_service_used_by_order_cannot_be_deleted():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    admin = models.User(phone="+989120009911", role="admin")
    customer = models.User(phone="+989120009912", role="customer")
    db.add_all([admin, customer])
    db.flush()
    root = models.Category(title="ساختمان", slug="taxonomy-delete-root")
    db.add(root)
    db.flush()
    subcategory = models.Category(title="تأسیسات", slug="taxonomy-delete-sub", parent_id=root.id)
    db.add(subcategory)
    db.flush()
    profession = models.Profession(category_id=subcategory.id, title="لوله‌کش", slug="taxonomy-delete-profession")
    db.add(profession)
    db.flush()
    catalog_service = models.CatalogService(
        profession_id=profession.id,
        title="رفع نشتی",
        slug="taxonomy-delete-service",
    )
    db.add(catalog_service)
    db.flush()
    order = models.Order(
        customer_id=customer.id,
        category_id=subcategory.id,
        taxonomy_service_id=catalog_service.id,
        title="رفع نشتی آب",
    )
    db.add(order)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.delete(f"/api/v1/admin/catalog-services/{catalog_service.id}")
            assert response.status_code == 409
            assert db.get(models.CatalogService, catalog_service.id) is not None
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()



def test_qa_admin_can_approve_without_identity_images_and_filter_by_taxonomy(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    admin = models.User(phone="+989120009101", role="admin")
    provider_user = models.User(phone="+989120009102", full_name="علی متخصص")
    other_user = models.User(phone="+989120009103", full_name="رضا متخصص")
    db.add_all([admin, provider_user, other_user])
    db.flush()
    root = models.Category(title="ساختمان", slug="qa-provider-root")
    other_root = models.Category(title="خودرو", slug="qa-provider-other-root")
    db.add_all([root, other_root])
    db.flush()
    service_category = models.Category(title="تأسیسات", slug="qa-provider-sub", parent_id=root.id)
    other_category = models.Category(title="مکانیکی", slug="qa-provider-other-sub", parent_id=other_root.id)
    db.add_all([service_category, other_category])
    db.flush()
    profession = models.Profession(category_id=service_category.id, title="لوله‌کش", slug="qa-provider-plumber")
    other_profession = models.Profession(category_id=other_category.id, title="مکانیک", slug="qa-provider-mechanic")
    db.add_all([profession, other_profession])
    db.flush()
    profile = models.ProviderProfile(user_id=provider_user.id, profession_id=profession.id, headline="لوله‌کش ساختمان")
    other_profile = models.ProviderProfile(user_id=other_user.id, profession_id=other_profession.id, headline="مکانیک خودرو")
    db.add_all([profile, other_profile])
    db.commit()
    monkeypatch.setattr(settings, "environment", "staging")
    monkeypatch.setattr(settings, "media_root", str(tmp_path / "media"))

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/admin/providers",
                params={"verification_status": "pending", "category_id": str(service_category.id),
                        "profession_id": str(profession.id), "q": "علی"},
            )
            assert response.status_code == 200
            items = response.json()["items"]
            assert len(items) == 1
            assert items[0]["id"] == str(profile.id)
            assert items[0]["profession_title"] == "لوله‌کش"
            assert items[0]["category_title"] == "تأسیسات"
            assert items[0]["can_approve_without_documents"] is True
            approved = client.patch(
                f"/api/v1/admin/providers/{profile.id}/verification",
                json={"verification_status": "approved"},
            )
            assert approved.status_code == 200
            assert approved.json()["is_verified"] is True
            assert approved.json()["verification_status"] == "approved"
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_qa_provider_onboarding_can_be_submitted_without_identity_documents(monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    user = models.User(phone="+989120009201", full_name="متخصص آزمایشی")
    db.add(user)
    db.flush()
    root = models.Category(title="ساختمان", slug="qa-onboarding-root")
    db.add(root)
    db.flush()
    category = models.Category(title="تأسیسات", slug="qa-onboarding-sub", parent_id=root.id)
    db.add(category)
    db.flush()
    profession = models.Profession(category_id=category.id, title="برق‌کار", slug="qa-onboarding-electrician")
    db.add(profession)
    db.flush()
    draft = models.ProviderOnboardingDraft(
        user_id=user.id,
        current_step=5,
        status="draft",
        data={
            "headline": "برق‌کار ساختمان",
            "bio": "متخصص آزمایشی",
            "profession_id": str(profession.id),
            "address": "تهران، خیابان نمونه، پلاک ۱۰",
            "postal_code": "1234567890",
        },
    )
    db.add(draft)
    db.commit()
    monkeypatch.setattr(settings, "environment", "staging")

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/providers/me/onboarding/submit")
            assert response.status_code == 201
            assert response.json()["status"] == "submitted"
            profile = db.query(models.ProviderProfile).filter_by(user_id=user.id).one()
            assert profile.verification_status == "pending"
            assert profile.is_verified is False
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()


def test_auth_mode_exposes_identity_document_optional_only_in_qa(monkeypatch):
    monkeypatch.setattr(settings, "environment", "staging")
    with TestClient(app) as client:
        qa_mode = client.get("/api/v1/auth/mode")
        assert qa_mode.status_code == 200
        assert qa_mode.json()["provider_documents_optional"] is True

    monkeypatch.setattr(settings, "environment", "production")
    with TestClient(app) as client:
        production_mode = client.get("/api/v1/auth/mode")
        assert production_mode.status_code == 200
        assert production_mode.json()["provider_documents_optional"] is False


def test_admin_can_edit_full_provider_identity_and_profession():
    engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    admin = models.User(phone="+989120008801", role="admin")
    provider_user = models.User(phone="+989120008802", full_name="نام قبلی")
    other_user = models.User(phone="+989120008803", full_name="کاربر دیگر")
    db.add_all([admin, provider_user, other_user])
    db.flush()
    category = models.Category(title="ساختمان", slug="admin-edit-provider-category")
    db.add(category)
    db.flush()
    profession = models.Profession(category_id=category.id, title="برق‌کار", slug="admin-edit-provider-profession")
    db.add(profession)
    db.flush()
    profile = models.ProviderProfile(user_id=provider_user.id, headline="عنوان قبلی", bio="معرفی قبلی")
    db.add(profile)
    db.commit()

    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        with TestClient(app) as client:
            response = client.patch(f"/api/v1/admin/providers/{profile.id}", json={
                "full_name": "نام جدید",
                "phone": "+989120008804",
                "profession_id": str(profession.id),
                "headline": "برق‌کار ساختمان",
                "bio": "دارای سابقه اجرای پروژه",
            })
            assert response.status_code == 200
            assert response.json()["phone"] == "+989120008804"
            db.refresh(provider_user)
            db.refresh(profile)
            assert provider_user.full_name == "نام جدید"
            assert provider_user.phone == "+989120008804"
            assert profile.profession_id == profession.id
            assert profile.headline == "برق‌کار ساختمان"
            assert profile.bio == "دارای سابقه اجرای پروژه"

            duplicate = client.patch(f"/api/v1/admin/providers/{profile.id}", json={"phone": other_user.phone})
            assert duplicate.status_code == 409
    finally:
        app.dependency_overrides.clear()
        db.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
