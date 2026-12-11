"""Idempotently seed clearly labelled demo specialists for the public directory.

This script creates synthetic provider accounts and provider-owned services only.
It never creates customers, orders, quotes, reviews, credentials, or real activity.
All public demo names end in «نمونه» and bios clearly identify the profiles as demos.

Run explicitly from backend/: FORSAT_SEED_DEMO_DATA=1 python -m scripts.seed_demo
"""
import os

from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Category, ProviderProfile, Service, User

if os.getenv("FORSAT_SEED_DEMO_DATA") != "1":
    raise SystemExit("Set FORSAT_SEED_DEMO_DATA=1 to confirm demo data creation.")

CITIES = [
    ("تهران", 51.3890, 35.6892),
    ("کرج", 50.9916, 35.8400),
    ("اصفهان", 51.6680, 32.6546),
    ("شیراز", 52.5311, 29.5926),
    ("مشهد", 59.6168, 36.2605),
    ("تبریز", 46.2919, 38.0962),
    ("رشت", 49.5891, 37.2808),
    ("قم", 50.8764, 34.6399),
]
NAMES = [
    "آرمان رضایی", "نگار احمدی", "پارسا کریمی", "سارا محمدی", "امیر حسینی",
    "مهتاب جعفری", "محمد مرادی", "الهام صادقی", "حسین موسوی", "ندا اکبری",
    "پویا قاسمی", "آرزو رحیمی", "میلاد حیدری", "بهاره نوری", "عرفان کاظمی",
    "ترانه امینی", "مهدی عباسی", "مهسا یوسفی", "علی رستمی", "نیلوفر شریفی",
]
BIO = (
    "این حساب و اطلاعات آن صرفاً نمونه نمایشی سامانه فرصت است؛ "
    "شخص، سوابق، موقعیت و خدمات درج‌شده واقعی نیستند و برای نمایش امکانات سایت ساخته شده‌اند."
)

def main():
    with SessionLocal() as db:
        categories = db.scalars(
            select(Category).where(
                Category.parent_id.is_not(None),
                Category.is_active.is_(True),
            ).order_by(Category.sort_order, Category.title)
        ).all()
        if not categories:
            raise SystemExit("No active service subcategories found. Run seed_catalog first.")

        created_providers = 0
        created_services = 0
        for index in range(40):
            phone = f"+989990000{index + 1:03d}"
            city, longitude, latitude = CITIES[index % len(CITIES)]
            name = f"{NAMES[index % len(NAMES)]} نمونه"
            primary_category = categories[(index * 3) % len(categories)]
            user = db.scalar(select(User).where(User.phone == phone))
            if user is None:
                user = User(phone=phone, full_name=name, role="provider", is_active=True)
                db.add(user)
                db.flush()
            else:
                user.full_name = name
                user.role = "provider"
                user.is_active = True

            profile = db.scalar(
                select(ProviderProfile).where(ProviderProfile.user_id == user.id)
            )
            if profile is None:
                profile = ProviderProfile(user_id=user.id)
                db.add(profile)
                db.flush()
                created_providers += 1

            profile.headline = f"متخصص {primary_category.title} · {city} · نمونه"
            profile.bio = BIO
            # The explicit «نمونه» label distinguishes these demo profiles from real,
            # identity-verified professionals while allowing the demo directory to show them.
            profile.is_verified = True
            profile.verification_status = "approved"
            profile.is_accepting_orders = True

            for offset in range(3):
                category = categories[(index * 3 + offset) % len(categories)]
                title = f"خدمت نمونه: {category.title}"
                service = db.scalar(
                    select(Service).where(
                        Service.provider_id == profile.id,
                        Service.category_id == category.id,
                        Service.title == title,
                    )
                )
                if service is None:
                    service = Service(
                        provider_id=profile.id,
                        category_id=category.id,
                        title=title,
                        description=BIO,
                        pricing_mode="quote",
                        base_price_rial=None,
                        is_active=True,
                    )
                    db.add(service)
                    db.flush()
                    created_services += 1

                if db.bind.dialect.name == "postgresql":
                    db.execute(text("""
                        INSERT INTO service_locations (service_id, label, location, radius_meters)
                        SELECT :service_id, :label,
                               ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography,
                               15000
                        WHERE NOT EXISTS (
                            SELECT 1 FROM service_locations WHERE service_id = :service_id
                        )
                    """), {
                        "service_id": service.id,
                        "label": f"{city} · موقعیت نمونه",
                        "longitude": longitude,
                        "latitude": latitude,
                    })

        db.commit()
        total = db.scalar(select(User.id).join(
            ProviderProfile, ProviderProfile.user_id == User.id
        ).where(User.phone.like("+989990000%"))) or None
        print(
            f"Demo directory seed complete: 40 clearly labelled provider accounts; "
            f"{created_providers} profiles and {created_services} services inserted. "
            f"No customers, orders, quotes, or reviews were created."
        )


if __name__ == "__main__":
    main()
