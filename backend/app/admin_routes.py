from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.db import get_db
from app.models import Category, Order, ProviderProfile, User, Service, Quote, ProviderReview, PortfolioItem
from app.schemas import AdminProviderReviewUpdate
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/admin", tags=["administration"])


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return current_user




class AdminCategoryCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=140, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=2000)
    parent_id: UUID | None = None
    sort_order: int = 0


class AdminCategoryUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    slug: str | None = Field(default=None, min_length=2, max_length=140, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=2000)
    parent_id: UUID | None = None
    sort_order: int | None = None
    is_active: bool | None = None


def _category_dict(category: Category) -> dict:
    return {
        "id": str(category.id),
        "title": category.title,
        "slug": category.slug,
        "description": category.description,
        "parent_id": str(category.parent_id) if category.parent_id else None,
        "is_active": category.is_active,
        "sort_order": category.sort_order,
    }


@router.get("/categories")
def admin_list_categories(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    categories = db.scalars(
        select(Category).order_by(Category.sort_order.asc(), Category.title.asc())
    ).all()
    return {"items": [_category_dict(category) for category in categories]}


@router.post("/categories", status_code=201)
def admin_create_category(
    payload: AdminCategoryCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    if payload.parent_id and db.get(Category, payload.parent_id) is None:
        raise HTTPException(status_code=404, detail="Parent category not found.")
    category = Category(**payload.model_dump())
    db.add(category)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category slug already exists.")
    db.refresh(category)
    return _category_dict(category)


@router.patch("/categories/{category_id}")
def admin_update_category(
    category_id: UUID,
    payload: AdminCategoryUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("parent_id") == category.id:
        raise HTTPException(status_code=400, detail="A category cannot be its own parent.")
    if changes.get("parent_id") and db.get(Category, changes["parent_id"]) is None:
        raise HTTPException(status_code=404, detail="Parent category not found.")
    for key, value in changes.items():
        setattr(category, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Category slug already exists.")
    db.refresh(category)
    return _category_dict(category)




class AdminProviderCreate(BaseModel):
    user_id: UUID
    headline: str = Field(min_length=3, max_length=180)
    bio: str | None = Field(default=None, max_length=5000)


class AdminProviderUpdate(BaseModel):
    headline: str | None = Field(default=None, min_length=3, max_length=180)
    bio: str | None = Field(default=None, max_length=5000)


def _provider_dict(profile: ProviderProfile, phone: str | None) -> dict:
    return {
        "id": str(profile.id),
        "user_id": str(profile.user_id),
        "phone": phone,
        "headline": profile.headline,
        "bio": profile.bio,
        "verification_status": profile.verification_status,
        "is_verified": profile.is_verified,
        "is_accepting_orders": profile.is_accepting_orders,
        "created_at": profile.created_at,
    }


@router.delete("/categories/{category_id}", status_code=204)
def admin_delete_category(
    category_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    has_children = db.scalar(select(Category.id).where(Category.parent_id == category.id).limit(1))
    has_services = db.scalar(select(Service.id).where(Service.category_id == category.id).limit(1))
    has_orders = db.scalar(select(Order.id).where(Order.category_id == category.id).limit(1))
    if has_children or has_services or has_orders:
        raise HTTPException(
            status_code=409,
            detail="Category is in use by child categories, services, or orders; move those records first.",
        )
    db.delete(category)
    db.commit()


@router.post("/providers", status_code=201)
def admin_create_provider(
    payload: AdminProviderCreate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    user = db.get(User, payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Provider user not found.")
    if user.role != "provider":
        raise HTTPException(status_code=409, detail="Selected user is not registered as a provider.")
    existing = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == user.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Provider profile already exists.")
    profile = ProviderProfile(user_id=user.id, headline=payload.headline, bio=payload.bio)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return _provider_dict(profile, user.phone)


@router.patch("/providers/{provider_id}")
def admin_update_provider(
    provider_id: UUID,
    payload: AdminProviderUpdate,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    profile = db.get(ProviderProfile, provider_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    user = db.get(User, profile.user_id)
    return _provider_dict(profile, user.phone if user else None)


@router.delete("/providers/{provider_id}", status_code=204)
def admin_delete_provider(
    provider_id: UUID,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    profile = db.get(ProviderProfile, provider_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    references = [
        db.scalar(select(Service.id).where(Service.provider_id == profile.id).limit(1)),
        db.scalar(select(Quote.id).where(Quote.provider_id == profile.id).limit(1)),
        db.scalar(select(ProviderReview.id).where(ProviderReview.provider_id == profile.id).limit(1)),
        db.scalar(select(PortfolioItem.id).where(PortfolioItem.provider_id == profile.id).limit(1)),
        db.scalar(select(Order.id).where(
            (Order.target_provider_id == profile.id) | (Order.assigned_provider_id == profile.id)
        ).limit(1)),
    ]
    if any(references):
        raise HTTPException(
            status_code=409,
            detail="Provider has related services, quotes, reviews, portfolio items, or orders; delete or reassign them first.",
        )
    db.delete(profile)
    db.commit()


@router.get("/customers")
def admin_list_customers(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.execute(
        select(User, func.count(Order.id))
        .outerjoin(Order, Order.customer_id == User.id)
        .where(User.role == "customer")
        .group_by(User.id)
        .order_by(User.created_at.desc())
        .limit(500)
    ).all()
    return {"items": [{
        "id": str(user.id),
        "phone": user.phone,
        "full_name": user.full_name,
        "orders_count": orders_count,
        "created_at": user.created_at,
        "is_active": user.is_active,
    } for user, orders_count in rows]}


@router.get("/providers")
def list_provider_verification_queue(
    verification_status: str = Query(default="pending", pattern=r"^(pending|approved|rejected)$"),
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    rows = db.execute(
        select(ProviderProfile, User.phone)
        .join(User, User.id == ProviderProfile.user_id)
        .where(ProviderProfile.verification_status == verification_status)
        .order_by(ProviderProfile.created_at.asc())
        .limit(100)
    ).all()
    return {
        "items": [
            {
                "id": str(profile.id),
                "user_id": str(profile.user_id),
                "phone": phone,
                "headline": profile.headline,
                "bio": profile.bio,
                "verification_status": profile.verification_status,
                "created_at": profile.created_at,
            }
            for profile, phone in rows
        ],
        "status": verification_status,
        "limit": 100,
    }


@router.patch("/providers/{provider_id}/verification")
def review_provider_verification(
    provider_id: UUID,
    payload: AdminProviderReviewUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    profile = db.scalar(
        select(ProviderProfile)
        .where(ProviderProfile.id == provider_id)
        .with_for_update()
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")

    profile.verification_status = payload.verification_status
    profile.is_verified = payload.verification_status == "approved"
    profile.verification_reviewed_at = datetime.now(timezone.utc)
    profile.verification_reviewed_by_user_id = admin.id
    db.commit()
    db.refresh(profile)
    return {
        "id": str(profile.id),
        "user_id": str(profile.user_id),
        "is_verified": profile.is_verified,
        "verification_status": profile.verification_status,
        "verification_reviewed_at": profile.verification_reviewed_at,
        "verification_reviewed_by_user_id": str(profile.verification_reviewed_by_user_id),
    }

 
@router.get("/orders")
def list_all_orders(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.execute(
        select(Order, User.phone).join(User, User.id == Order.customer_id)
        .order_by(Order.created_at.desc()).limit(500)
    ).all()
    return {"items": [{
        "id": str(order.id), "customer_phone": phone, "title": order.title,
        "description": order.description, "status": order.status,
        "request_mode": order.request_mode, "scheduled_at": order.scheduled_at,
        "agreed_price_rial": order.agreed_price_rial,
        "target_provider_id": str(order.target_provider_id) if order.target_provider_id else None,
        "assigned_provider_id": str(order.assigned_provider_id) if order.assigned_provider_id else None,
        "location_latitude": order.location_latitude,
        "location_longitude": order.location_longitude,
        "created_at": order.created_at,
    } for order, phone in rows]}


@router.get("/overview")
def admin_overview(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return {
        "orders_total": db.scalar(select(func.count(Order.id))) or 0,
        "orders_open": db.scalar(select(func.count(Order.id)).where(Order.status.in_(["open", "quoted"]))) or 0,
        "orders_in_progress": db.scalar(select(func.count(Order.id)).where(Order.status == "in_progress")) or 0,
        "orders_completed": db.scalar(select(func.count(Order.id)).where(Order.status == "completed")) or 0,
        "providers_total": db.scalar(select(func.count(ProviderProfile.id))) or 0,
        "providers_pending": db.scalar(select(func.count(ProviderProfile.id)).where(ProviderProfile.verification_status == "pending")) or 0,
        "customers_total": db.scalar(select(func.count(User.id)).where(User.role == "customer")) or 0,
    }
