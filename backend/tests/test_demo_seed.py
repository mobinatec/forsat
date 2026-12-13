from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import CatalogService, Category, Order, Profession, ProviderProfile, Service, User
from scripts import seed_demo


def test_demo_seed_is_idempotent_and_creates_only_labelled_provider_data(monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        roots = [Category(title=f"دسته {i}", slug=f"root-{i}") for i in range(4)]
        session.add_all(roots)
        session.flush()
        children = [
            Category(title=f"زیرگروه {i}", slug=f"child-{i}", parent_id=roots[i % 4].id)
            for i in range(40)
        ]
        session.add_all(children)
        session.flush()
        professions = [
            Profession(category_id=child.id, title=f"تخصص {i}", slug=f"profession-{i}")
            for i, child in enumerate(children)
        ]
        session.add_all(professions)
        session.flush()
        catalog_services = [
            CatalogService(profession_id=profession.id, title=f"خدمت {i}", slug=f"catalog-service-{i}")
            for i, profession in enumerate(professions)
        ]
        session.add_all(catalog_services)
        session.commit()

        monkeypatch.setattr(seed_demo, "SessionLocal", lambda: session)
        seed_demo.seed_demo_providers()
        seed_demo.seed_demo_providers()

        assert session.scalar(select(func.count(User.id)).where(User.phone.is_(None), User.role == "provider")) == 40
        assert session.scalar(select(func.count(ProviderProfile.id))) == 40
        assert session.scalar(select(func.count(Service.id))) == 120
        assert session.scalar(select(func.count(Order.id))) == 0
        assert session.scalar(select(func.count(ProviderProfile.id)).where(ProviderProfile.profession_id.is_not(None))) == 40
        assert session.scalar(select(func.count(Service.id)).where(Service.catalog_service_id.is_not(None))) == 120

        demo_users = session.scalars(
            select(User).where(User.phone.is_(None), User.role == "provider")
        ).all()
        assert all(user.full_name and user.full_name.endswith("نمونه") for user in demo_users)
        assert all(user.phone is None for user in demo_users)

        demo_profiles = session.scalars(select(ProviderProfile)).all()
        assert all(not profile.is_verified for profile in demo_profiles)
        assert all(profile.verification_status == "pending" for profile in demo_profiles)
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
