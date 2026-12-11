"""Fail deployment when the shared public taxonomy or API is empty."""
import json
from urllib.parse import urlencode
from urllib.request import urlopen

from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Category, CatalogService, Profession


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
    print("ACTIVE TAXONOMY COUNTS " + " ".join(f"{key}={value}" for key, value in counts.items()), flush=True)
    if not all(counts.values()):
        raise SystemExit("Public taxonomy seed is incomplete.")
    categories_api = api_items("/api/v1/categories")
    professions_api = api_items("/api/v1/professions?" + urlencode({"category_id": category_id}))
    services_api = api_items("/api/v1/catalog-services?" + urlencode({"profession_id": profession_id}))
    api_counts = (len(categories_api), len(professions_api), len(services_api))
    print(f"PUBLIC TAXONOMY API COUNTS categories={api_counts[0]} professions_sample={api_counts[1]} services_sample={api_counts[2]}", flush=True)
    if not all(api_counts):
        raise SystemExit("Public taxonomy API returned an empty category, profession, or service list.")


if __name__ == "__main__":
    main()
