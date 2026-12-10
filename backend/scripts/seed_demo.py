"""Opt-in demo data for local/staging environments only.

Run from backend/: FORSAT_SEED_DEMO_DATA=1 python -m scripts.seed_demo
All generated phone numbers are synthetic +989990000xxx values.
"""
import os
import random

from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Category, Order, ProviderProfile, Service, User

if os.getenv("FORSAT_SEED_DEMO_DATA") != "1":
    raise SystemExit("Set FORSAT_SEED_DEMO_DATA=1 to confirm this is a demo database.")

random.seed(1402)
catalog = {
    "تعمیرات و نگهداری منزل": ["لوله‌کشی", "برق‌کاری", "تعمیر کولر", "تعمیر پکیج", "نجاری", "نقاشی ساختمان"],
    "نظافت و شست‌وشو": ["نظافت منزل", "شست‌وشوی مبل", "قالیشویی", "نظافت راه‌پله"],
    "ساختمان و بازسازی": ["کاشی‌کاری", "گچ‌کاری", "کابینت", "کناف", "عایق‌کاری"],
    "حمل‌ونقل": ["اسباب‌کشی", "باربری", "بسته‌بندی", "حمل بار سبک"],
    "دیجیتال و فناوری": ["تعمیر موبایل", "تعمیر لپ‌تاپ", "شبکه", "طراحی سایت", "پشتیبانی رایانه"],
    "آموزش": ["آموزش زبان", "تدریس ریاضی", "موسیقی", "برنامه‌نویسی"],
    "زیبایی و سلامت غیرپزشکی": ["آرایشگری", "مراقبت پوست", "ماساژ ریلکسی", "مربی ورزش"],
    "خودرو": ["مکانیکی", "باتری خودرو", "کارواش", "صافکاری"],
    "فضای سبز و حیوانات": ["باغبانی", "نگهداری گل", "نگهداری حیوانات خانگی"],
    "مراسم و رویداد": ["عکاسی", "فیلم‌برداری", "پذیرایی", "موسیقی مراسم"],
}

provider_names = [
    "علی رضایی", "مریم احمدی", "محمد کریمی", "سارا محمدی", "رضا حسینی",
    "نگار جعفری", "امیرحسین مرادی", "الهام صادقی", "حسین موسوی", "ندا اکبری",
    "پارسا قاسمی", "آرزو رحیمی", "میلاد حیدری", "بهاره نوری", "پویا رستمی",
    "نازنین شریفی", "مهدی عباسی", "مهسا یوسفی", "عرفان کاظمی", "ترانه امینی",
]
cities = ["تهران", "کرج", "اصفهان", "شیراز", "مشهد", "تبریز", "رشت", "قم"]
city_coordinates = [(51.3890, 35.6892), (50.9916, 35.8400), (51.6680, 32.6546), (52.5311, 29.5926), (59.6168, 36.2605), (46.2919, 38.0962), (49.5891, 37.2808), (50.8764, 34.6399)]
descriptions = [
    "ارائه خدمات تخصصی با ابزار کامل و رعایت اصول ایمنی.",
    "بازدید، اعلام هزینه شفاف و هماهنگی پیش از شروع کار.",
    "دارای نمونه‌کار و تجربه در پروژه‌های خانگی و تجاری.",
    "پاسخ‌گویی سریع، زمان‌بندی منظم و ضمانت کیفیت خدمات.",
]

with SessionLocal() as db:
    category_by_title = {}
    for parent_title, children in catalog.items():
        parent = db.scalar(select(Category).where(Category.slug == f"demo-{len(category_by_title)+1}"))
        if parent is None:
            parent = Category(title=parent_title, slug=f"demo-{len(category_by_title)+1}",
                               description="دسته آزمایشی برای نمایش ساختار چندسطحی", sort_order=len(category_by_title))
            db.add(parent)
            db.flush()
        category_by_title[parent_title] = parent
        for child_title in children:
            slug = f"demo-{parent.id.hex[:8]}-{len(category_by_title)}-{children.index(child_title)}"
            child = db.scalar(select(Category).where(Category.slug == slug))
            if child is None:
                child = Category(title=child_title, slug=slug, parent_id=parent.id,
                                 description=f"زیرشاخه آزمایشی {child_title}", sort_order=children.index(child_title))
                db.add(child)
                db.flush()
            category_by_title[child_title] = child

    providers = []
    for i in range(40):
        phone = f"+989990000{(i + 1):03d}"
        user = db.scalar(select(User).where(User.phone == phone))
        if user is None:
            user = User(phone=phone, full_name=provider_names[i % len(provider_names)], role="provider")
            db.add(user)
            db.flush()
        profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == user.id))
        if profile is None:
            profile = ProviderProfile(user_id=user.id,
                headline=f"{list(catalog.values())[i % len(catalog)][0]} · {cities[i % len(cities)]}",
                bio=descriptions[i % len(descriptions)],
                is_verified=(i % 3 != 0),
                verification_status="approved" if i % 3 != 0 else "pending",
                is_accepting_orders=True)
            db.add(profile)
            db.flush()
        providers.append(profile)

    customers = []
    for i in range(80):
        phone = f"+989991000{(i + 1):03d}"
        user = db.scalar(select(User).where(User.phone == phone))
        if user is None:
            user = User(phone=phone, full_name=f"کاربر نمونه {i + 1:02d}", role="customer")
            db.add(user)
            db.flush()
        customers.append(user)

    child_categories = [c for title, c in category_by_title.items() if title not in catalog]
    services = []
    for i in range(120):
        provider = providers[i % len(providers)]
        category = child_categories[i % len(child_categories)]
        title = category.title
        service = db.scalar(select(Service).where(Service.provider_id == provider.id,
                                                   Service.category_id == category.id,
                                                   Service.title == title))
        if service is None:
            pricing_modes = ["fixed", "hourly", "project", "quote"]
            mode = pricing_modes[i % len(pricing_modes)]
            service = Service(provider_id=provider.id, category_id=category.id,
                title=title, description=descriptions[i % len(descriptions)],
                pricing_mode=mode, base_price_rial=(500_000 + (i % 15) * 125_000) if mode in {"fixed", "hourly", "project"} else None,
                is_active=True)
            db.add(service)
            db.flush()
        services.append(service)
        if db.bind.dialect.name == "postgresql":
            lon, lat = city_coordinates[i % len(city_coordinates)]
            db.execute(text("""
                INSERT INTO service_locations (service_id, label, location, radius_meters)
                SELECT :service_id, :label,
                       ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, 15000
                WHERE NOT EXISTS (
                    SELECT 1 FROM service_locations WHERE service_id = :service_id
                )
            """), {"service_id": service.id, "label": cities[i % len(cities)], "lon": lon, "lat": lat})

    statuses = ["open", "quoted", "accepted", "in_progress", "completed"]
    for i in range(60):
        customer = customers[i % len(customers)]
        service = services[i % len(services)]
        exists = db.scalar(select(Order).where(Order.customer_id == customer.id,
                                               Order.title == f"درخواست آزمایشی {i + 1:03d}"))
        if exists is None:
            db.add(Order(customer_id=customer.id, category_id=service.category_id,
                service_id=service.id, title=f"درخواست آزمایشی {i + 1:03d}",
                description=f"نمونه درخواست برای نمایش گردش‌کار · محدوده: {cities[i % len(cities)]}",
                status=statuses[i % len(statuses)],
                agreed_price_rial=service.base_price_rial if statuses[i % len(statuses)] in {"accepted", "in_progress", "completed"} else None))

    db.commit()
    print(f"Seeded {len(category_by_title)} categories, {len(providers)} providers, "
          f"{len(customers)} customers, {len(services)} services and 60 demo orders.")
