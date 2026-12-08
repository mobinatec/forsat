from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Category, ProviderProfile, Service, User
from app.schemas import (
    ProviderAvailabilityUpdate, ProviderProfileCreate, ProviderProfileRead, ServiceCreate, ServiceRead, ServiceStatusUpdate,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["providers-and-services"])


@router.post("/providers/me", response_model=ProviderProfileRead, status_code=status.HTTP_201_CREATED)
def create_provider_profile(
    payload: ProviderProfileCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    existing = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Provider profile already exists.")
    profile = ProviderProfile(
        user_id=current_user.id,
        headline=payload.headline,
        bio=payload.bio,
    )
    current_user.role = "provider"
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/providers/me", response_model=ProviderProfileRead)
def get_provider_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    return profile


@router.patch("/providers/me/availability", response_model=ProviderProfileRead)
def update_provider_availability(
    payload: ProviderAvailabilityUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    profile.is_accepting_orders = payload.is_accepting_orders
    db.commit()
    db.refresh(profile)
    return profile


@router.post("/services", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None or not provider.is_accepting_orders:
        raise HTTPException(status_code=403, detail="An active provider profile is required.")
    category = db.get(Category, payload.category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=404, detail="Active category not found.")
    if payload.pricing_mode == "quote" and payload.base_price_rial is not None:
        raise HTTPException(status_code=422, detail="Quote-based services cannot set a base price.")
    if payload.pricing_mode != "quote" and payload.base_price_rial is None:
        raise HTTPException(status_code=422, detail="This pricing mode requires a base price.")
    service = Service(
        provider_id=provider.id,
        category_id=category.id,
        title=payload.title,
        description=payload.description,
        pricing_mode=payload.pricing_mode,
        base_price_rial=payload.base_price_rial,
    )
    db.add(service)
    db.commit()
    db.refresh(service)
    return service


@router.get("/services")
def list_services(
    category_id: UUID | None = None,
    pricing_mode: str | None = Query(default=None, pattern=r"^(fixed|quote|hourly|project)$"),
    q: str | None = Query(default=None, min_length=2, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = [Service.is_active.is_(True), ProviderProfile.is_accepting_orders.is_(True)]
    if category_id is not None:
        filters.append(Service.category_id == category_id)
    if pricing_mode is not None:
        filters.append(Service.pricing_mode == pricing_mode)
    if q is not None:
        term = f"%{q.strip()}%"
        filters.append(or_(Service.title.ilike(term), Service.description.ilike(term)))

    total = db.scalar(
        select(func.count(Service.id))
        .join(ProviderProfile, ProviderProfile.id == Service.provider_id)
        .where(*filters)
    ) or 0
    items = db.scalars(
        select(Service)
        .join(ProviderProfile, ProviderProfile.id == Service.provider_id)
        .where(*filters)
        .order_by(Service.created_at.desc(), Service.title)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [ServiceRead.model_validate(item).model_dump(mode="json") for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }



@router.patch("/services/{service_id}/status", response_model=ServiceRead)
def update_service_status(
    service_id: UUID,
    payload: ServiceStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="A provider profile is required.")
    service = db.get(Service, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found.")
    if service.provider_id != provider.id:
        raise HTTPException(status_code=403, detail="You can only manage your own services.")
    service.is_active = payload.is_active
    db.commit()
    db.refresh(service)
    return service
