from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base
from app.models import Category, Order, ProviderProfile, Service, User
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
        session.commit()

        monkeypatch.setattr(seed_demo, "SessionLocal", lambda: session)
        seed_demo.seed_demo_providers()
        seed_demo.seed_demo_providers()

        assert session.scalar(select(func.count(User.id)).where(User.phone.is_(None), User.role == "provider")) == 40
        assert session.scalar(select(func.count(ProviderProfile.id))) == 40
        assert session.scalar(select(func.count(Service.id))) == 120
        assert session.scalar(select(func.count(Order.id))) == 0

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
