from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import (
    CatalogService, Order, ProviderLiveLocation, ProviderProfile,
    ProviderReview, Service, User,
)

router = APIRouter(prefix="/api/v1", tags=["instant-marketplace"])


@router.get("/providers/nearby-available")
def nearby_available_providers(
    taxonomy_service_id: UUID,
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_meters: int = Query(default=25000, ge=500, le=100000),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Return consented, recently-online specialists for one exact catalog service.

    Precise provider coordinates are used only for server-side distance calculation
    and are never returned to the customer.
    """
    catalog_service = db.get(CatalogService, taxonomy_service_id)
    if catalog_service is None or not catalog_service.is_active:
        raise HTTPException(status_code=404, detail="خدمت انتخاب‌شده فعال نیست.")

    now = datetime.now(timezone.utc)
    avg_rating = (
        select(func.avg(ProviderReview.rating))
        .where(ProviderReview.provider_id == ProviderProfile.id)
        .correlate(ProviderProfile).scalar_subquery()
    )
    review_count = (
        select(func.count(ProviderReview.id))
        .where(ProviderReview.provider_id == ProviderProfile.id)
        .correlate(ProviderProfile).scalar_subquery()
    )
    rows = db.execute(
        select(ProviderProfile, User.full_name, Service, ProviderLiveLocation,
               avg_rating.label("average_rating"), review_count.label("review_count"))
        .join(User, User.id == ProviderProfile.user_id)
        .join(Service, Service.provider_id == ProviderProfile.id)
        .join(ProviderLiveLocation, ProviderLiveLocation.provider_id == ProviderProfile.id)
        .where(
            Service.is_active.is_(True),
            Service.catalog_service_id == catalog_service.id,
            ProviderProfile.is_verified.is_(True),
            ProviderProfile.verification_status == "approved",
            ProviderProfile.is_accepting_orders.is_(True),
            ProviderProfile.is_suspended.is_(False),
            ProviderProfile.is_terminated.is_(False),
            ProviderLiveLocation.consented.is_(True),
            ProviderLiveLocation.expires_at > now,
            (ProviderProfile.bio.is_(None) |
             ~ProviderProfile.bio.ilike("%صرفاً نمونه نمایشی سامانه فرصت%")),
        )
        .limit(500)
    ).all()

    candidates = []
    for profile, full_name, service, live, rating, reviews in rows:
        lat1, lon1, lat2, lon2 = map(
            radians, (latitude, longitude, live.latitude, live.longitude)
        )
        dlat, dlon = lat2 - lat1, lon2 - lon1
        haversine = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
        distance = int(6_371_000 * 2 * asin(sqrt(min(1.0, haversine))))
        if distance > radius_meters:
            continue
        candidates.append({
            "provider_id": str(profile.id),
            "display_name": full_name or "متخصص فرصت",
            "headline": profile.headline,
            "service_id": str(service.id),
            "service_title": service.title,
            "pricing_mode": service.pricing_mode,
            "base_price_rial": service.base_price_rial,
            "distance_meters": distance,
            "performance_score": round(float(profile.performance_score or 0), 1),
            "provider_tier": profile.provider_tier,
            "average_rating": round(float(rating), 2) if rating is not None else None,
            "review_count": int(reviews or 0),
            "is_verified": True,
            "online": True,
        })

    # Distance is the primary dispatch signal; reputation breaks close-distance ties.
    candidates.sort(key=lambda x: (
        x["distance_meters"],
        -(x["performance_score"]),
        -(x["average_rating"] or 0),
        -x["review_count"],
    ))
    return {
        "items": candidates[:limit],
        "total": len(candidates),
        "service_id": str(catalog_service.id),
        "radius_meters": radius_meters,
        "as_of": now,
        "message": "فقط متخصصان تأییدشده با اشتراک موقعیت فعال و آخرین موقعیت معتبر نمایش داده می‌شوند.",
    }
