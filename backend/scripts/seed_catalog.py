"""Idempotently seed the public service taxonomy without creating fake users or orders.

Run from backend/: python -m scripts.seed_catalog
Safe for production: only inserts missing categories and does not overwrite existing data.
"""
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Category

CATALOG = {
    "home-repair": ("تعمیرات و نگهداری منزل", [
        ("plumbing", "لوله‌کشی و رفع نشتی"),
        ("electrical", "برق‌کاری ساختمان"),
        ("appliance-repair", "تعمیر لوازم خانگی"),
        ("cooling-heating", "سرویس کولر و پکیج"),
        ("carpentry", "نجاری و کابینت"),
        ("painting", "نقاشی ساختمان"),
    ]),
    "cleaning": ("نظافت و شست‌وشو", [
        ("home-cleaning", "نظافت منزل"),
        ("sofa-cleaning", "مبل‌شویی"),
        ("carpet-cleaning", "قالیشویی"),
        ("window-cleaning", "شیشه‌شویی"),
    ]),
    "construction": ("ساختمان و بازسازی", [
        ("tiling", "کاشی و سرامیک"),
        ("plastering", "گچ‌کاری"),
        ("renovation", "بازسازی"),
        ("insulation", "عایق‌کاری"),
    ]),
    "moving": ("حمل‌ونقل و اسباب‌کشی", [
        ("moving-home", "اسباب‌کشی منزل"),
        ("freight", "حمل بار"),
        ("packing", "بسته‌بندی اثاثیه"),
    ]),
    "technology": ("دیجیتال و فناوری", [
        ("phone-repair", "تعمیر موبایل"),
        ("computer-repair", "تعمیر لپ‌تاپ و رایانه"),
        ("web-design", "طراحی سایت"),
        ("network", "شبکه و دوربین"),
    ]),
    "education": ("آموزش", [
        ("language", "آموزش زبان"),
        ("math", "تدریس ریاضی"),
        ("music", "آموزش موسیقی"),
        ("programming", "آموزش برنامه‌نویسی"),
    ]),
    "beauty-lifestyle": ("زیبایی و سبک زندگی", [
        ("hair", "آرایش و پیرایش"),
        ("skin-care", "مراقبت پوست"),
        ("fitness", "مربی خصوصی ورزش"),
    ]),
    "automotive": ("خدمات خودرو", [
        ("mechanic", "مکانیکی سیار"),
        ("battery", "باتری خودرو"),
        ("car-wash", "کارواش در محل"),
    ]),
    "garden-pets": ("فضای سبز و حیوانات", [
        ("gardening", "باغبانی و هرس"),
        ("pet-care", "نگهداری حیوانات خانگی"),
    ]),
    "events": ("مراسم و رویداد", [
        ("photography", "عکاسی مراسم"),
        ("catering", "پذیرایی مراسم"),
        ("videography", "فیلم‌برداری"),
    ]),
}


def get_or_create(db, slug, title, parent_id=None, sort_order=0):
    item = db.scalar(select(Category).where(Category.slug == slug))
    if item is None:
        item = Category(
            slug=slug,
            title=title,
            parent_id=parent_id,
            sort_order=sort_order,
            is_active=True,
        )
        db.add(item)
        db.flush()
    return item


def main():
    with SessionLocal() as db:
        for parent_order, (parent_slug, (parent_title, children)) in enumerate(CATALOG.items()):
            parent = get_or_create(db, parent_slug, parent_title, sort_order=parent_order)
            for child_order, (child_slug, child_title) in enumerate(children):
                get_or_create(
                    db,
                    f"{parent_slug}-{child_slug}",
                    child_title,
                    parent_id=parent.id,
                    sort_order=child_order,
                )
        db.commit()
        total = db.scalar(select(Category).where(Category.is_active.is_(True)).count()) if False else len(CATALOG)
        print(f"Forsat catalog seeded: {len(CATALOG)} parent categories and "
              f"{sum(len(children) for _, children in CATALOG.values())} subcategories.")


if __name__ == "__main__":
    main()
