from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ProviderProfile, Service, User
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["service-locations"])


def _require_postgis(db: Session) -> None:
    if db.get_bind().dialect.name != "postgresql":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Nearby service search requires PostgreSQL with PostGIS.",
        )


@router.post("/services/{service_id}/locations", status_code=status.HTTP_201_CREATED)
def add_service_location(
    service_id: UUID,
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    label: str | None = Query(default=None, min_length=1, max_length=160),
    radius_meters: int = Query(default=10000, ge=100, le=100000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_postgis(db)
    service = db.scalar(
        text("""
            SELECT s.id
            FROM services AS s
            JOIN provider_profiles AS p ON p.id = s.provider_id
            WHERE s.id = :service_id AND p.user_id = :user_id
        """),
        {"service_id": service_id, "user_id": current_user.id},
    )
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found.")

    result = db.execute(
        text("""
            INSERT INTO service_locations (service_id, label, location, radius_meters)
            VALUES (
                :service_id,
                :label,
                ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography,
                :radius_meters
            )
            RETURNING id
        """),
        {
            "service_id": service_id,
            "label": label,
            "latitude": latitude,
            "longitude": longitude,
            "radius_meters": radius_meters,
        },
    ).scalar_one()
    db.commit()
    return {
        "id": str(result),
        "service_id": str(service_id),
        "latitude": latitude,
        "longitude": longitude,
        "radius_meters": radius_meters,
        "label": label,
    }


@router.get("/services/nearby")
def list_nearby_services(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    radius_km: float = Query(default=10, gt=0, le=100),
    category_id: UUID | None = None,
    pricing_mode: str | None = Query(default=None, pattern=r"^(fixed|quote|hourly|project)$"),
    q: str | None = Query(default=None, min_length=2, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    _require_postgis(db)
    filters = [
        "s.is_active IS TRUE",
        "p.is_accepting_orders IS TRUE",
        "ST_DWithin(sl.location, ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography, LEAST(:radius_meters, sl.radius_meters))",
    ]
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "radius_meters": int(radius_km * 1000),
        "offset": (page - 1) * page_size,
        "limit": page_size,
    }
    if category_id is not None:
        filters.append("s.category_id = :category_id")
        params["category_id"] = category_id
    if pricing_mode is not None:
        filters.append("s.pricing_mode = :pricing_mode")
        params["pricing_mode"] = pricing_mode
    if q is not None:
        filters.append("(s.title ILIKE :term OR s.description ILIKE :term)")
        params["term"] = f"%{q.strip()}%"

    where_clause = " AND ".join(filters)
    total = db.execute(
        text(f"""
            SELECT COUNT(DISTINCT s.id)
            FROM services AS s
            JOIN provider_profiles AS p ON p.id = s.provider_id
            JOIN service_locations AS sl ON sl.service_id = s.id
            WHERE {where_clause}
        """),
        params,
    ).scalar_one()
    rows = db.execute(
        text(f"""
            SELECT *
            FROM (
              SELECT DISTINCT ON (s.id)
                s.id AS service_id,
                s.provider_id,
                s.category_id,
                s.title,
                s.description,
                s.pricing_mode,
                s.base_price_rial,
                p.is_verified,
                sl.label AS location_label,
                sl.radius_meters AS coverage_radius_meters,
                ST_Y(sl.location::geometry) AS latitude,
                ST_X(sl.location::geometry) AS longitude,
                ST_Distance(
                    sl.location,
                    ST_SetSRID(ST_MakePoint(:longitude, :latitude), 4326)::geography
                ) AS distance_meters
            FROM services AS s
            JOIN provider_profiles AS p ON p.id = s.provider_id
            JOIN service_locations AS sl ON sl.service_id = s.id
            WHERE {where_clause}
              ORDER BY s.id, distance_meters ASC
            ) AS nearest
            ORDER BY distance_meters ASC
            OFFSET :offset LIMIT :limit
        """),
        params,
    ).mappings().all()
    return {
        "items": [
            {
                **{key: (str(value) if isinstance(value, UUID) else value) for key, value in row.items()},
                "distance_meters": round(float(row["distance_meters"]), 1),
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "radius_km": radius_km,
    }
