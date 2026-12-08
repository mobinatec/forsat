from fastapi import Depends, FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Category

app = FastAPI(
    title="Forsat API",
    description="پلتفرم جامع سفارش و ارائه خدمات",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/status", tags=["system"])
def api_status() -> dict[str, str]:
    return {"service": "forsat-api", "version": "0.1.0"}


@app.get("/api/v1/categories", tags=["catalog"])
def list_categories(db: Session = Depends(get_db)) -> dict[str, list[dict]]:
    categories = db.scalars(
        select(Category)
        .where(Category.is_active.is_(True))
        .order_by(Category.sort_order, Category.title)
    ).all()
    return {
        "items": [
            {
                "id": str(category.id),
                "title": category.title,
                "slug": category.slug,
                "description": category.description,
                "parent_id": str(category.parent_id) if category.parent_id else None,
            }
            for category in categories
        ]
    }
