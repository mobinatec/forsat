from datetime import datetime, timezone
from math import asin, cos, radians, sin, sqrt
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CatalogService, Profession, Category, GeoUnit, Order, ProviderProfile, ProviderLiveLocation, ProviderServiceArea, Quote, Service, User
from app.schemas import OrderCreate, OrderRead, QuoteCreate, QuoteRead
from app.security import get_current_user
from app.payment_routes import require_order_paid, settle_order_payment


router = APIRouter(prefix="/api/v1", tags=["orders"])


def _provider_covers_order(db: Session, provider: ProviderProfile, order: Order) -> bool:
    """Apply configured coverage areas; providers without areas retain legacy nationwide eligibility."""
    areas = db.scalars(
        select(ProviderServiceArea).where(
            ProviderServiceArea.provider_id == provider.id,
            ProviderServiceArea.is_active.is_(True),
        )
    ).all()
    if not areas:
        return True

    for area in areas:
        if (
            area.radius_meters is not None
            and area.center_latitude is not None
            and area.center_longitude is not None
            and order.location_latitude is not None
            and order.location_longitude is not None
        ):
            lat1, lon1, lat2, lon2 = map(
                radians,
                (area.center_latitude, area.center_longitude,
                 order.location_latitude, order.location_longitude),
            )
            dlat, dlon = lat2 - lat1, lon2 - lon1
            haversine = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
            distance_meters = 6_371_000 * 2 * asin(sqrt(min(1.0, haversine)))
            if distance_meters <= area.radius_meters:
                return True

        if area.geo_unit_id is not None and order.location_geo_unit_id is not None:
            current_id = order.location_geo_unit_id
            visited = set()
            while current_id is not None and current_id not in visited:
                if current_id == area.geo_unit_id:
                    return True
                visited.add(current_id)
                unit = db.get(GeoUnit, current_id)
                current_id = unit.parent_id if unit is not None else None

    return False


@router.post("/orders", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    category = db.get(Category, payload.category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=404, detail="Category not found.")
    if payload.location_geo_unit_id is not None:
        location_unit = db.get(GeoUnit, payload.location_geo_unit_id)
        if location_unit is None or not location_unit.is_active:
            raise HTTPException(status_code=404, detail="محدوده جغرافیایی محل خدمت معتبر یا فعال نیست.")
    service = None
    if payload.service_id is not None:
        service = db.get(Service, payload.service_id)
        if service is None or not service.is_active or service.category_id != payload.category_id:
            raise HTTPException(status_code=404, detail="Active service not found in this category.")
    taxonomy_service = None
    if payload.taxonomy_service_id is not None:
        taxonomy_service = db.get(CatalogService, payload.taxonomy_service_id)
        if taxonomy_service is None or not taxonomy_service.is_active:
            raise HTTPException(status_code=404, detail="خدمت انتخاب‌شده در فهرست فعال نیست.")
        profession = db.get(Profession, taxonomy_service.profession_id)
        if profession is None or not profession.is_active or profession.category_id != category.id:
            raise HTTPException(status_code=422, detail="خدمت انتخاب‌شده با دسته‌بندی درخواست هم‌خوانی ندارد.")
    if payload.target_provider_id is not None and (service is None or service.provider_id != payload.target_provider_id):
        raise HTTPException(status_code=422, detail="Selected specialist does not own this service.")
    if payload.request_mode == "selected" and payload.target_provider_id is None:
        raise HTTPException(status_code=422, detail="A specialist must be selected for this request mode.")
    if payload.request_mode == "immediate" and payload.scheduled_at is not None:
        raise HTTPException(status_code=422, detail="Immediate requests cannot have a scheduled time.")
    if (payload.location_latitude is None) != (payload.location_longitude is None):
        raise HTTPException(status_code=422, detail="Both location coordinates must be supplied together.")
    if payload.request_mode == "immediate" and payload.location_latitude is None:
        raise HTTPException(status_code=422, detail="Immediate requests require the customer's location.")
    if payload.request_mode == "scheduled" and payload.scheduled_at is None:
        raise HTTPException(status_code=422, detail="A scheduled request requires a visit time.")
    if payload.request_mode == "scheduled" and payload.target_provider_id is None:
        raise HTTPException(status_code=422, detail="A scheduled request must identify the selected specialist.")
    order = Order(
        customer_id=current_user.id,
        category_id=payload.category_id,
        service_id=payload.service_id,
        taxonomy_service_id=payload.taxonomy_service_id,
        request_mode=payload.request_mode,
        target_provider_id=payload.target_provider_id,
        location_latitude=payload.location_latitude,
        location_longitude=payload.location_longitude,
        location_geo_unit_id=payload.location_geo_unit_id,
        location_address=payload.location_address,
        location_postal_code=payload.location_postal_code,
        title=payload.title,
        description=payload.description,
        scheduled_at=payload.scheduled_at,
        status="open",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


@router.get("/orders")
def list_my_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    orders = db.scalars(
        select(Order)
        .where(Order.customer_id == current_user.id)
        .order_by(Order.created_at.desc())
    ).all()
    result = []
    for order in orders:
        item = OrderRead.model_validate(order).model_dump(mode="json")
        item["assigned_provider"] = None
        if order.assigned_provider_id is not None:
            profile = db.get(ProviderProfile, order.assigned_provider_id)
            if profile is not None:
                user = db.get(User, profile.user_id)
                item["assigned_provider"] = {
                    "id": str(profile.id),
                    "code": str(profile.id).replace("-", "")[:8].upper(),
                    "display_name": user.full_name if user and user.full_name else "متخصص فرصت",
                    "headline": profile.headline,
                    "avatar_url": f"/media/{profile.avatar_file_name}" if profile.avatar_file_name else None,
                    "is_verified": profile.is_verified and profile.verification_status == "approved",
                }
        result.append(item)
    return result


@router.get("/provider/orders/incoming")
def list_incoming_provider_orders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="A provider profile is required.")
    if not provider.is_verified or provider.verification_status != "approved" or provider.is_suspended or provider.is_terminated or not provider.is_accepting_orders:
        raise HTTPException(status_code=403, detail="تأیید هویت متخصص برای دریافت سفارش الزامی است.")
    eligible_service = select(Service.id).where(
        Service.provider_id == provider.id,
        Service.category_id == Order.category_id,
        Service.is_active.is_(True),
        or_(Order.taxonomy_service_id.is_(None), Service.catalog_service_id == Order.taxonomy_service_id),
    ).exists()
    orders = db.scalars(
        select(Order).where(
            Order.status.in_(["open", "quoted"]),
            eligible_service,
            ~select(Quote.id).where(Quote.order_id == Order.id, Quote.provider_id == provider.id).exists(),
            ((Order.request_mode == "immediate") & (Order.target_provider_id.is_(None)) & (
                (Order.assigned_provider_id.is_(None)) | (Order.assigned_provider_id == provider.id)
            ))
            | ((Order.request_mode == "marketplace") & (Order.target_provider_id.is_(None)))
            | ((Order.request_mode.in_(["selected", "scheduled"])) & (Order.target_provider_id == provider.id))
        ).order_by(Order.created_at.asc()).limit(100)
    ).all()
    # Configured coverage areas restrict matching; providers without areas keep legacy eligibility.
    orders = [order for order in orders if _provider_covers_order(db, provider, order)]
    immediate_distances = {}
    now = datetime.now(timezone.utc)
    filtered_orders = []
    live = db.get(ProviderLiveLocation, provider.id)
    expiry = live.expires_at if live is not None else None
    if expiry is not None and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    for order in orders:
        if order.request_mode == "immediate":
            if live is None or not live.consented or expiry is None or expiry <= now or order.location_latitude is None or order.location_longitude is None:
                continue
            lat1, lon1, lat2, lon2 = map(radians, (live.latitude, live.longitude, order.location_latitude, order.location_longitude))
            dlat, dlon = lat2 - lat1, lon2 - lon1
            distance = 6_371_000 * 2 * asin(sqrt(min(1.0, sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2)))
            if distance > 25_000:
                continue
            immediate_distances[str(order.id)] = distance
        filtered_orders.append(order)
    orders = sorted(filtered_orders, key=lambda order: (
        0 if order.request_mode == "immediate" else 1,
        immediate_distances.get(str(order.id), float("inf")),
        order.created_at,
    ))
    # Do not expose a customer's exact address or GPS to every eligible provider.
    # Precise location is returned only by the assigned-orders endpoint.
    result = []
    for order in orders:
        item = OrderRead.model_validate(order).model_dump(mode="json")
        item.pop("location_latitude", None)
        item.pop("location_longitude", None)
        item.pop("location_address", None)
        item.pop("location_postal_code", None)
        area = db.get(GeoUnit, order.location_geo_unit_id) if order.location_geo_unit_id else None
        item["location_area_name"] = area.name if area else None
        result.append(item)
    return result


@router.post("/orders/{order_id}/accept", response_model=OrderRead)
def accept_immediate_order(order_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Lock the order row so exactly one eligible specialist can win acceptance."""
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None or not provider.is_verified or provider.verification_status != "approved" or provider.is_suspended or provider.is_terminated or not provider.is_accepting_orders:
        raise HTTPException(status_code=403, detail="متخصص باید تأیید شده و آنلاین باشد تا سفارش بپذیرد.")
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.status != "open" or order.request_mode not in {"immediate", "selected"} or order.assigned_provider_id is not None:
        raise HTTPException(status_code=409, detail="This request is no longer available for acceptance.")
    if order.target_provider_id is not None and order.target_provider_id != provider.id:
        raise HTTPException(status_code=403, detail="This request is addressed to another specialist.")
    has_matching_service = db.scalar(select(Service.id).where(
        Service.provider_id == provider.id,
        Service.category_id == order.category_id,
        Service.is_active.is_(True),
        or_(order.taxonomy_service_id is None, Service.catalog_service_id == order.taxonomy_service_id),
    ).limit(1))
    if has_matching_service is None:
        raise HTTPException(status_code=403, detail="You do not offer an active service in this category.")
    if not _provider_covers_order(db, provider, order):
        raise HTTPException(status_code=403, detail="This request is outside your service area.")
    order.assigned_provider_id = provider.id
    # The specialist is assigned, but the customer has not approved the final price yet.
    # Keep the order open until the provider submits a quote and the customer accepts it.
    db.commit()
    db.refresh(order)
    return order


@router.post(
    "/orders/{order_id}/quotes",
    response_model=QuoteRead,
    status_code=status.HTTP_201_CREATED,
)
def create_quote(
    order_id: UUID,
    payload: QuoteCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(
        select(ProviderProfile).where(ProviderProfile.user_id == current_user.id)
    )
    if provider is None or not provider.is_verified or provider.verification_status != "approved" or provider.is_suspended or provider.is_terminated or not provider.is_accepting_orders:
        raise HTTPException(status_code=403, detail="متخصص باید تأیید شده و آنلاین باشد تا پیشنهاد ارسال کند.")
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.customer_id == current_user.id:
        raise HTTPException(status_code=403, detail="Customers cannot quote on their own orders.")
    matching_service = db.scalar(select(Service.id).where(
        Service.provider_id == provider.id,
        Service.category_id == order.category_id,
        Service.is_active.is_(True),
        or_(order.taxonomy_service_id is None, Service.catalog_service_id == order.taxonomy_service_id),
    ).limit(1))
    if matching_service is None:
        raise HTTPException(status_code=403, detail="You do not offer an active service in this category.")
    if not _provider_covers_order(db, provider, order):
        raise HTTPException(status_code=403, detail="This request is outside your service area.")
    if order.status not in {"open", "quoted"}:
        raise HTTPException(status_code=409, detail="This order is not accepting quotes.")
    if order.request_mode == "immediate" and order.assigned_provider_id != provider.id:
        raise HTTPException(status_code=403, detail="Accept this immediate request before sending a final quote.")
    if order.target_provider_id is not None and order.target_provider_id != provider.id:
        raise HTTPException(status_code=403, detail="This request is addressed to another specialist.")
    if payload.valid_until is not None and payload.valid_until.tzinfo is None:
        raise HTTPException(status_code=422, detail="valid_until must include a timezone.")
    existing = db.scalar(
        select(Quote).where(Quote.order_id == order.id, Quote.provider_id == provider.id)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="This provider has already quoted on this order.")
    quote = Quote(
        order_id=order.id,
        provider_id=provider.id,
        price_rial=payload.price_rial,
        message=payload.message,
        estimated_duration_hours=payload.estimated_duration_hours,
        valid_until=payload.valid_until,
        status="pending",
    )
    order.status = "quoted"
    db.add(quote)
    db.commit()
    db.refresh(quote)
    return quote


@router.get("/orders/{order_id}/quotes", response_model=list[QuoteRead])
def list_order_quotes(
    order_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the customer can view quotes.")
    return db.scalars(
        select(Quote)
        .where(Quote.order_id == order.id)
        .order_by(Quote.created_at.asc())
    ).all()


@router.post("/orders/{order_id}/quotes/{quote_id}/accept", response_model=OrderRead)
def accept_quote(
    order_id: UUID,
    quote_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the customer can accept a quote.")
    if order.status not in {"open", "quoted"}:
        raise HTTPException(status_code=409, detail="This order cannot accept a quote.")
    quote = db.scalar(
        select(Quote)
        .where(Quote.id == quote_id, Quote.order_id == order.id)
        .with_for_update()
    )
    if quote is None:
        raise HTTPException(status_code=404, detail="Quote not found.")
    if quote.status != "pending":
        raise HTTPException(status_code=409, detail="This quote is no longer pending.")
    if quote.valid_until is not None and quote.valid_until <= datetime.now(timezone.utc):
        quote.status = "expired"
        db.commit()
        raise HTTPException(status_code=409, detail="This quote has expired.")
    quote.status = "accepted"
    order.status = "accepted"
    order.agreed_price_rial = quote.price_rial
    order.assigned_provider_id = quote.provider_id
    other_quotes = db.scalars(
        select(Quote).where(
            Quote.order_id == order.id,
            Quote.id != quote.id,
            Quote.status == "pending",
        )
    ).all()
    for other in other_quotes:
        other.status = "rejected"
    db.commit()
    db.refresh(order)
    return order


def _require_assigned_provider(db: Session, order: Order, current_user: User) -> Quote:
    provider = db.scalar(
        select(ProviderProfile).where(ProviderProfile.user_id == current_user.id)
    )
    if provider is None:
        raise HTTPException(status_code=403, detail="A provider profile is required.")
    if order.assigned_provider_id == provider.id:
        return None
    accepted_quote = db.scalar(
        select(Quote).where(
            Quote.order_id == order.id,
            Quote.provider_id == provider.id,
            Quote.status == "accepted",
        )
    )
    if accepted_quote is None:
        raise HTTPException(status_code=403, detail="Only the assigned provider can update this order.")
    return accepted_quote


@router.post("/orders/{order_id}/cancel", response_model=OrderRead)
def cancel_order(
    order_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the customer can cancel this order.")
    if order.status not in {"open", "quoted"}:
        raise HTTPException(status_code=409, detail="This order can no longer be cancelled.")
    order.status = "cancelled"
    for quote in db.scalars(
        select(Quote).where(Quote.order_id == order.id, Quote.status == "pending")
    ).all():
        quote.status = "rejected"
    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/start", response_model=OrderRead)
def start_order(
    order_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.status != "accepted":
        raise HTTPException(status_code=409, detail="Only accepted orders can be started.")
    _require_assigned_provider(db, order, current_user)
    require_order_paid(db, order)
    order.status = "in_progress"
    db.commit()
    db.refresh(order)
    return order


@router.post("/orders/{order_id}/complete", response_model=OrderRead)
def complete_order(
    order_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.status != "in_progress":
        raise HTTPException(status_code=409, detail="Only in-progress orders can be completed.")
    _require_assigned_provider(db, order, current_user)
    settle_order_payment(db, order)
    order.status = "completed"
    db.commit()
    db.refresh(order)
    return order


@router.get("/orders/{order_id}/nearby-providers")
def list_nearby_providers_for_immediate_order(
    order_id: UUID,
    radius_km: float = 25.0,
    limit: int = 30,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return only consented, recently located, verified and available specialists, nearest first."""
    if db.get_bind().dialect.name != "postgresql":
        raise HTTPException(status_code=503, detail="جست‌وجوی متخصصان نزدیک به PostGIS نیاز دارد.")
    if not 1 <= radius_km <= 100 or not 1 <= limit <= 100:
        raise HTTPException(status_code=422, detail="محدوده جست‌وجو نامعتبر است.")
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="سفارش پیدا نشد.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="فقط ثبت‌کننده سفارش می‌تواند متخصصان نزدیک را ببیند.")
    if order.request_mode != "immediate" or order.status != "open" or order.assigned_provider_id is not None:
        raise HTTPException(status_code=409, detail="این سفارش دیگر در مرحله انتخاب متخصص آنی نیست.")
    if order.location_latitude is None or order.location_longitude is None:
        raise HTTPException(status_code=422, detail="موقعیت مکانی سفارش ثبت نشده است.")
    selected_service = db.get(Service, order.service_id) if order.service_id is not None else None
    catalog_service_id = order.taxonomy_service_id or (selected_service.catalog_service_id if selected_service is not None else None)
    service_title = selected_service.title if selected_service is not None and catalog_service_id is None else None
    rows = db.execute(text("""
        SELECT p.id AS provider_id, u.full_name, p.headline, p.avatar_file_name, p.provider_tier,
               p.performance_score,
               ST_Distance(
                 ST_SetSRID(ST_MakePoint(pl.longitude, pl.latitude),4326)::geography,
                 ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography
               ) AS distance_meters,
               s.id AS service_id, s.title AS service_title, s.pricing_mode, s.base_price_rial
        FROM provider_profiles p
        JOIN users u ON u.id=p.user_id
        JOIN provider_live_locations pl ON pl.provider_id=p.id
        JOIN services s ON s.provider_id=p.id
        WHERE p.is_verified IS TRUE AND p.verification_status='approved'
          AND p.is_accepting_orders IS TRUE AND p.is_suspended IS FALSE
          AND p.is_terminated IS FALSE AND u.is_active IS TRUE
          AND pl.consented IS TRUE AND pl.expires_at > now()
          AND s.is_active IS TRUE AND s.category_id=:category_id
          AND (:catalog_service_id IS NULL OR s.catalog_service_id=:catalog_service_id)
          AND (:service_title IS NULL OR lower(s.title)=lower(:service_title))
          AND ST_DWithin(
              ST_SetSRID(ST_MakePoint(pl.longitude,pl.latitude),4326)::geography,
              ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography,
              :radius_meters
          )
          AND (
            NOT EXISTS (SELECT 1 FROM provider_service_areas psa
                        WHERE psa.provider_id=p.id AND psa.is_active IS TRUE)
            OR EXISTS (
              SELECT 1 FROM provider_service_areas psa
              WHERE psa.provider_id=p.id AND psa.is_active IS TRUE AND (
                (psa.radius_meters IS NOT NULL AND psa.center_latitude IS NOT NULL
                 AND psa.center_longitude IS NOT NULL AND ST_DWithin(
                   ST_SetSRID(ST_MakePoint(psa.center_longitude,psa.center_latitude),4326)::geography,
                   ST_SetSRID(ST_MakePoint(:longitude,:latitude),4326)::geography,
                   LEAST(psa.radius_meters,:radius_meters)))
                OR (psa.geo_unit_id IS NOT NULL AND :geo_unit_id IS NOT NULL AND EXISTS (
                  SELECT 1 FROM geo_units gu WHERE gu.id=:geo_unit_id
                  AND (gu.id=psa.geo_unit_id OR gu.parent_id=psa.geo_unit_id)))
              )
            )
          )
        ORDER BY distance_meters ASC, p.performance_score DESC
        LIMIT :limit
    """), {
        "longitude": order.location_longitude, "latitude": order.location_latitude,
        "category_id": order.category_id, "catalog_service_id": catalog_service_id, "service_title": service_title,
        "radius_meters": int(radius_km * 1000), "limit": limit,
        "geo_unit_id": order.location_geo_unit_id,
    }).mappings().all()
    return {"items": [{
        "provider_id": str(x["provider_id"]), "full_name": x["full_name"],
        "headline": x["headline"], "avatar_url": f"/media/{x['avatar_file_name']}" if x["avatar_file_name"] else None,
        "tier": x["provider_tier"],
        "performance_score": float(x["performance_score"]),
        "distance_meters": round(float(x["distance_meters"]), 1),
        "service_id": str(x["service_id"]), "service_title": x["service_title"],
        "pricing_mode": x["pricing_mode"], "base_price_rial": x["base_price_rial"],
    } for x in rows], "total": len(rows), "radius_km": radius_km,
       "sort": "distance_then_performance", "location_shared": False}
