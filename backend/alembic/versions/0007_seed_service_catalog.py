"""Seed the canonical service taxonomy.

Revision ID: 0007_seed_service_catalog
Revises: 0006_provider_portfolio
"""
from __future__ import annotations

import uuid

from alembic import op
from sqlalchemy import text

revision = "0007_seed_service_catalog"
down_revision = "0006_provider_portfolio"
branch_labels = None
depends_on = None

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


def _insert_category(conn, slug: str, title: str, parent_id, sort_order: int):
    existing = conn.execute(
        text("SELECT id FROM categories WHERE slug = :slug"), {"slug": slug}
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    category_id = uuid.uuid4()
    conn.execute(
        text("""
            INSERT INTO categories (id, title, slug, parent_id, is_active, sort_order)
            VALUES (:id, :title, :slug, :parent_id, TRUE, :sort_order)
        """),
        {
            "id": category_id,
            "title": title,
            "slug": slug,
            "parent_id": parent_id,
            "sort_order": sort_order,
        },
    )
    return category_id


def upgrade() -> None:
    conn = op.get_bind()
    for parent_order, (parent_slug, (parent_title, children)) in enumerate(CATALOG.items()):
        parent_id = _insert_category(conn, parent_slug, parent_title, None, parent_order)
        for child_order, (child_slug, child_title) in enumerate(children):
            _insert_category(
                conn,
                f"{parent_slug}-{child_slug}",
                child_title,
                parent_id,
                child_order,
            )


def downgrade() -> None:
    # Preserve taxonomy rows: services may already reference these categories.
    pass
