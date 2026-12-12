"""Fail deployment when the public taxonomy or demo directory is incomplete.

Existing QA orders are test data and must survive repeated deployments; they are
reported for visibility but do not invalidate the idempotent demo seed.
"""
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from sqlalchemy import func, or_, select

from app.db import SessionLocal
from app.models import Category, CatalogService, Order, Profession, ProviderProfile, Service, User


def api_items(path: str) -> list[dict]:
    with urlopen("http://127.0.0.1:8000" + path, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload.get("items", [])


def main() -> None:
    with SessionLocal() as db:
        counts = {
            "categories": db.scalar(select(func.count()).select_from(Category).where(Category.is_active.is_(True))) or 0,
            "professions": db.scalar(select(func.count()).select_from(Profession).where(Profession.is_active.is_(True))) or 0,
            "catalog_services": db.scalar(select(func.count()).select_from(CatalogService).where(CatalogService.is_active.is_(True))) or 0,
        }
        profession = db.scalar(select(Profession).join(CatalogService, CatalogService.profession_id == Profession.id).where(Profession.is_active.is_(True), CatalogService.is_active.is_(True)).order_by(Profession.sort_order))
        if profession is None:
            raise SystemExit("No active profession exists in the shared database.")
        profession_id = str(profession.id)
        category_id = str(profession.category_id)
        demo_rows = db.execute(
            select(ProviderProfile, User)
            .join(User, User.id == ProviderProfile.user_id)
            .where(ProviderProfile.bio.ilike("%صرفاً نمونه نمایشی سامانه فرصت%"))
        ).all()
        demo_profile_ids = [profile.id for profile, _user in demo_rows]
        demo_service_count = db.scalar(
            select(func.count(Service.id)).where(
                Service.provider_id.in_(demo_profile_ids),
                Service.is_active.is_(True),
            )
        ) if demo_profile_ids else 0
        demo_order_count = db.scalar(
            select(func.count(Order.id)).where(or_(
                Order.target_provider_id.in_(demo_profile_ids),
                Order.assigned_provider_id.in_(demo_profile_ids),
                Order.service_id.in_(select(Service.id).where(Service.provider_id.in_(demo_profile_ids))),
            ))
        ) if demo_profile_ids else 0
        demo_accounts_valid = all(
            user.phone is None
            and (user.full_name or "").endswith("نمونه")
            and not profile.is_verified
            and profile.verification_status == "pending"
            for profile, user in demo_rows
        )
    print("ACTIVE TAXONOMY COUNTS " + " ".join(f"{key}={value}" for key, value in counts.items()), flush=True)
    print(
        f"DEMO DIRECTORY providers={len(demo_rows)} services={demo_service_count} "
        f"orders_linked_to_demo_providers={demo_order_count} accounts_valid={demo_accounts_valid}",
        flush=True,
    )
    if len(demo_rows) < 40 or demo_service_count < 120 or not demo_accounts_valid:
        raise SystemExit("Demo provider seed is incomplete or contains unsafe demo activity.")
    if not all(counts.values()):
        raise SystemExit("Public taxonomy seed is incomplete.")
    categories_api = api_items("/api/v1/categories")
    professions_api = api_items("/api/v1/professions?" + urlencode({"category_id": category_id}))
    services_api = api_items("/api/v1/catalog-services?" + urlencode({"profession_id": profession_id}))
    api_counts = (len(categories_api), len(professions_api), len(services_api))
    print(f"PUBLIC TAXONOMY API COUNTS categories={api_counts[0]} professions_sample={api_counts[1]} services_sample={api_counts[2]}", flush=True)
    if not all(api_counts):
        raise SystemExit("Public taxonomy API returned an empty category, profession, or service list.")
    providers_api = api_items("/api/v1/providers?" + urlencode({"q": "نمونه", "page_size": 48}))
    demo_api_count = sum(1 for item in providers_api if item.get("is_demo") is True)
    print(f"PUBLIC DEMO PROVIDER API COUNT providers={demo_api_count}", flush=True)
    if demo_api_count < 40:
        raise SystemExit("Public providers API does not expose all labelled demo specialists.")


if __name__ == "__main__":
    main()
