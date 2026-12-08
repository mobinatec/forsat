from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ProviderProfile, User
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/admin", tags=["administration"])


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return current_user


@router.get("/providers")
def list_provider_verification_queue(
    verification_status: Literal["pending", "approved", "rejected"] = Query(default="pending"),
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
    payload: dict,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    decision = payload.get("verification_status") if isinstance(payload, dict) else None
    if decision not in {"approved", "rejected"} or set(payload) != {"verification_status"}:
        raise HTTPException(
            status_code=422,
            detail="verification_status must be either 'approved' or 'rejected'.",
        )

    profile = db.scalar(
        select(ProviderProfile)
        .where(ProviderProfile.id == provider_id)
        .with_for_update()
    )
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")

    profile.verification_status = decision
    profile.is_verified = decision == "approved"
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
