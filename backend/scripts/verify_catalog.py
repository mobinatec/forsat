"""Fail deployment when the shared public taxonomy is empty or incomplete."""
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Category, CatalogService, Profession


def main() -> None:
    with SessionLocal() as db:
        counts = {
            "categories": db.scalar(select(func.count()).select_from(Category).where(Category.is_active.is_(True))) or 0,
            "professions": db.scalar(select(func.count()).select_from(Profession).where(Profession.is_active.is_(True))) or 0,
            "catalog_services": db.scalar(select(func.count()).select_from(CatalogService).where(CatalogService.is_active.is_(True))) or 0,
        }
    print("ACTIVE TAXONOMY COUNTS " + " ".join(f"{key}={value}" for key, value in counts.items()), flush=True)
    if not all(counts.values()):
        raise SystemExit("Public taxonomy seed is incomplete; refusing to report a healthy deployment.")


if __name__ == "__main__":
    main()
