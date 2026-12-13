from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.admin_routes import router as admin_router
from app.admin_auth import router as admin_auth_router
from app.admin_operations import router as admin_operations_router, ContentEntry
from app.auth import router as auth_router
from app.core import settings
from app.db import get_db
from app.models import Category, Profession, CatalogService
from app.routes import router as orders_router
from app.provider_routes import router as provider_router
from app.location_routes import router as location_router
from app.geo_routes import router as geo_router
from app.assistant_routes import router as assistant_router
from app.support_routes import router as support_router
from app.payment_routes import router as payment_router
from app.finance_admin_routes import router as finance_admin_router
from app.business_program_routes import router as business_program_router
from app.instant_discovery_routes import router as instant_discovery_router

app = FastAPI(title="Forsat API", description="پلتفرم جامع سفارش و ارائه خدمات", version="0.1.0")
app.include_router(auth_router)
app.include_router(admin_auth_router)
app.include_router(admin_router)
app.include_router(admin_operations_router)
app.include_router(provider_router)
app.include_router(location_router)
app.include_router(geo_router)
app.include_router(assistant_router)
app.include_router(support_router)
app.include_router(payment_router)
app.include_router(finance_admin_router)
app.include_router(business_program_router)
app.include_router(instant_discovery_router)
app.include_router(orders_router)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/status", tags=["system"])
def api_status() -> dict[str, str]:
    return {"service": "forsat-api", "version": "0.1.0"}




@app.get("/api/v1/content", tags=["public-content"])
def list_published_content(
    kind: str | None = Query(default=None, pattern=r"^(banner|page|announcement|faq|campaign)$"),
    db: Session = Depends(get_db),
):
    query = select(ContentEntry).where(ContentEntry.is_published.is_(True)).order_by(ContentEntry.updated_at.desc())
    if kind:
        query = query.where(ContentEntry.kind == kind)
    rows = db.scalars(query.limit(100)).all()
    return {"items": [
        {"id": str(item.id), "kind": item.kind, "slug": item.slug, "title": item.title,
         "body": item.body, "updated_at": item.updated_at}
        for item in rows
    ]}

@app.get("/api/v1/categories", tags=["catalog"])
def list_categories(db: Session = Depends(get_db)) -> dict[str, list[dict]]:
    categories = db.scalars(
        select(Category).where(Category.is_active.is_(True)).order_by(Category.sort_order, Category.title)
    ).all()
    return {"items": [
        {"id": str(c.id), "title": c.title, "slug": c.slug,
         "description": c.description, "parent_id": str(c.parent_id) if c.parent_id else None}
        for c in categories
    ]}


# Public portfolio assets use unguessable UUID filenames. Keep this directory on a
# persistent volume in container deployments; object storage can replace it later.
_media_root = Path(settings.media_root)
_media_root.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(_media_root)), name="media")



@app.get("/api/v1/professions", tags=["catalog"])
def list_professions(category_id: UUID | None = None, db: Session = Depends(get_db)):
    query = select(Profession).where(Profession.is_active.is_(True))
    if category_id is not None:
        selected_category = db.get(Category, category_id)
        if selected_category is None or not selected_category.is_active:
            raise HTTPException(status_code=404, detail="Active category not found.")
        if selected_category.parent_id is None:
            child_ids = db.scalars(select(Category.id).where(
                Category.parent_id == selected_category.id, Category.is_active.is_(True)
            )).all()
            query = query.where(Profession.category_id.in_([selected_category.id, *child_ids]))
        else:
            query = query.where(Profession.category_id == category_id)
    rows = db.scalars(query.order_by(Profession.sort_order, Profession.title)).all()
    return {"items": [{"id": str(x.id), "category_id": str(x.category_id), "title": x.title,
                       "slug": x.slug, "description": x.description} for x in rows]}


@app.get("/api/v1/catalog-services", tags=["catalog"])
def list_catalog_services(profession_id: UUID, db: Session = Depends(get_db)):
    rows = db.execute(
        select(CatalogService, Profession).join(Profession, Profession.id == CatalogService.profession_id)
        .where(CatalogService.profession_id == profession_id, CatalogService.is_active.is_(True), Profession.is_active.is_(True))
        .order_by(CatalogService.sort_order, CatalogService.title)
    ).all()
    return {"items": [{"id": str(service.id), "profession_id": str(service.profession_id), "category_id": str(profession.category_id),
                       "title": service.title, "slug": service.slug, "description": service.description}
                      for service, profession in rows]}
