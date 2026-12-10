from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Order, ProviderProfile, User
from app.schemas import AdminProviderReviewUpdate
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/admin", tags=["administration"])


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return current_user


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
