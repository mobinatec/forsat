from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import GeoUnit, ProviderLiveLocation, ProviderProfile, ProviderServiceArea, User, UserAddress
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["geography-and-location"])


class GeoUnitInput(BaseModel):
    parent_id: UUID | None = None
    unit_type: str = Field(pattern=r"^(country|province|county|district|city|village|tehran_region|tehran_neighborhood)$")
    name: str = Field(min_length=2, max_length=180)
    name_en: str | None = Field(default=None, max_length=180)
    normalized_name: str = Field(min_length=2, max_length=180)
    code: str | None = Field(default=None, max_length=80)
    source: str = Field(min_length=2, max_length=120)
    source_license: str | None = Field(default=None, max_length=240)
    centroid_latitude: float | None = Field(default=None, ge=-90, le=90)
    centroid_longitude: float | None = Field(default=None, ge=-180, le=180)
    sort_order: int = 0


class AddressInput(BaseModel):
    geo_unit_id: UUID | None = None
    title: str = Field(min_length=2, max_length=80)
    address_line: str = Field(min_length=8, max_length=1000)
    postal_code: str | None = Field(default=None, pattern=r"^\d{10}$")
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    is_default: bool = False


class LiveLocationInput(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    accuracy_meters: float | None = Field(default=None, ge=0, le=10000)
    consent: bool


class ServiceAreaInput(BaseModel):
    geo_unit_id: UUID | None = None
    radius_meters: int | None = Field(default=None, ge=100, le=200000)
    center_latitude: float | None = Field(default=None, ge=-90, le=90)
    center_longitude: float | None = Field(default=None, ge=-180, le=180)


def _geo_payload(item: GeoUnit) -> dict:
    return {"id": str(item.id), "parent_id": str(item.parent_id) if item.parent_id else None,
            "unit_type": item.unit_type, "name": item.name, "name_en": item.name_en, "code": item.code,
            "source": item.source, "source_license": item.source_license,
            "normalized_name": item.normalized_name, "sort_order": item.sort_order,
            "centroid_latitude": item.centroid_latitude, "centroid_longitude": item.centroid_longitude}


@router.get("/geo/units")
def list_geo_units(parent_id: UUID | None = None, unit_type: str | None = None,
                   q: str | None = Query(default=None, min_length=2, max_length=100),
                   db: Session = Depends(get_db)):
    query = select(GeoUnit).where(GeoUnit.is_active.is_(True))
    if parent_id is not None:
        query = query.where(GeoUnit.parent_id == parent_id)
    elif unit_type is None and q is None:
        query = query.where(GeoUnit.parent_id.is_(None))
    if unit_type:
        query = query.where(GeoUnit.unit_type == unit_type)
    if q:
        query = query.where(GeoUnit.normalized_name.ilike(f"%{q.strip()}%"))
    rows = db.scalars(query.order_by(GeoUnit.sort_order, GeoUnit.name).limit(500)).all()
    return {"items": [_geo_payload(x) for x in rows]}


@router.get("/admin/geo/units")
def admin_list_geo_units(unit_type: str | None = None,
                         q: str | None = Query(default=None, min_length=2, max_length=100),
                         db: Session = Depends(get_db),
                         current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="دسترسی مدیر سامانه لازم است.")
    query = select(GeoUnit)
    if unit_type:
        query = query.where(GeoUnit.unit_type == unit_type)
    if q:
        query = query.where(GeoUnit.normalized_name.ilike(f"%{q.strip()}%"))
    rows = db.scalars(query.order_by(GeoUnit.unit_type, GeoUnit.name).limit(2000)).all()
    return {"items": [_geo_payload(x) | {"is_active": x.is_active} for x in rows]}


@router.post("/admin/geo/units", status_code=201)
def create_geo_unit(payload: GeoUnitInput, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="دسترسی مدیر سامانه لازم است.")
    if payload.parent_id and db.get(GeoUnit, payload.parent_id) is None:
        raise HTTPException(status_code=404, detail="واحد جغرافیایی والد پیدا نشد.")
    item = GeoUnit(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return _geo_payload(item)


@router.put("/admin/geo/units/{unit_id}")
def update_geo_unit(unit_id: UUID, payload: GeoUnitInput, db: Session = Depends(get_db),
                    current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="دسترسی مدیر سامانه لازم است.")
    item = db.get(GeoUnit, unit_id)
    if item is None:
        raise HTTPException(status_code=404, detail="واحد جغرافیایی پیدا نشد.")
    if payload.parent_id == unit_id:
        raise HTTPException(status_code=422, detail="یک واحد جغرافیایی نمی‌تواند والد خودش باشد.")
    if payload.parent_id and db.get(GeoUnit, payload.parent_id) is None:
        raise HTTPException(status_code=404, detail="واحد جغرافیایی والد پیدا نشد.")
    for key, value in payload.model_dump().items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return _geo_payload(item)


@router.patch("/admin/geo/units/{unit_id}/status")
def set_geo_unit_status(unit_id: UUID, is_active: bool, db: Session = Depends(get_db),
                        current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(status_code=403, detail="دسترسی مدیر سامانه لازم است.")
    item = db.get(GeoUnit, unit_id)
    if item is None:
        raise HTTPException(status_code=404, detail="واحد جغرافیایی پیدا نشد.")
    item.is_active = is_active
    db.commit()
    return {"id": str(item.id), "is_active": item.is_active}


@router.get("/addresses")
def list_my_addresses(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = db.scalars(select(UserAddress).where(UserAddress.user_id == current_user.id)
                      .order_by(UserAddress.is_default.desc(), UserAddress.created_at.desc())).all()
    return {"items": [{"id": str(x.id), "geo_unit_id": str(x.geo_unit_id) if x.geo_unit_id else None,
        "title": x.title, "address_line": x.address_line, "postal_code": x.postal_code,
        "latitude": x.latitude, "longitude": x.longitude, "is_default": x.is_default} for x in rows]}


@router.post("/addresses", status_code=201)
def create_my_address(payload: AddressInput, db: Session = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    if (payload.latitude is None) != (payload.longitude is None):
        raise HTTPException(status_code=422, detail="مختصات طول و عرض باید هم‌زمان وارد شوند.")
    if payload.geo_unit_id and db.get(GeoUnit, payload.geo_unit_id) is None:
        raise HTTPException(status_code=404, detail="محدوده جغرافیایی انتخاب‌شده معتبر نیست.")
    if payload.is_default:
        for old in db.scalars(select(UserAddress).where(UserAddress.user_id == current_user.id)).all():
            old.is_default = False
    item = UserAddress(user_id=current_user.id, **payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": str(item.id), "title": item.title, "address_line": item.address_line,
            "geo_unit_id": str(item.geo_unit_id) if item.geo_unit_id else None,
            "latitude": item.latitude, "longitude": item.longitude, "is_default": item.is_default}


@router.delete("/addresses/{address_id}", status_code=204)
def delete_my_address(address_id: UUID, db: Session = Depends(get_db),
                      current_user: User = Depends(get_current_user)):
    item = db.get(UserAddress, address_id)
    if item is None or item.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="نشانی پیدا نشد.")
    db.delete(item)
    db.commit()


@router.put("/providers/me/location")
def update_provider_live_location(payload: LiveLocationInput, db: Session = Depends(get_db),
                                  current_user: User = Depends(get_current_user)):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="پروفایل متخصص لازم است.")
    if not payload.consent or not provider.is_accepting_orders:
        db.query(ProviderLiveLocation).filter(ProviderLiveLocation.provider_id == provider.id).delete()
        db.commit()
        return {"tracking": False, "message": "ردیابی موقعیت متوقف شد."}
    if payload.latitude is None or payload.longitude is None:
        raise HTTPException(status_code=422, detail="برای اشتراک موقعیت، مختصات GPS لازم است.")
    item = db.get(ProviderLiveLocation, provider.id)
    if item is None:
        item = ProviderLiveLocation(provider_id=provider.id, latitude=payload.latitude,
            longitude=payload.longitude, accuracy_meters=payload.accuracy_meters,
            consented=True, expires_at=datetime.now(timezone.utc) + timedelta(minutes=15))
        db.add(item)
    else:
        item.latitude, item.longitude = payload.latitude, payload.longitude
        item.accuracy_meters = payload.accuracy_meters
        item.consented = True
        item.updated_at = datetime.now(timezone.utc)
        item.expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)
    db.commit()
    return {"tracking": True, "expires_in_seconds": 900, "message": "موقعیت با رضایت شما برای ۱۵ دقیقه ذخیره شد."}


@router.get("/providers/me/service-areas")
def list_provider_service_areas(db: Session = Depends(get_db),
                                current_user: User = Depends(get_current_user)):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="پروفایل متخصص لازم است.")
    rows = db.scalars(select(ProviderServiceArea).where(ProviderServiceArea.provider_id == provider.id)).all()
    items = []
    for area in rows:
        unit = db.get(GeoUnit, area.geo_unit_id) if area.geo_unit_id else None
        items.append({
            "id": str(area.id),
            "geo_unit_id": str(area.geo_unit_id) if area.geo_unit_id else None,
            "geo_unit_name": unit.name if unit else None,
            "geo_unit_type": unit.unit_type if unit else None,
            "radius_meters": area.radius_meters,
            "center_latitude": area.center_latitude,
            "center_longitude": area.center_longitude,
            "is_active": area.is_active,
        })
    return {"items": items}


@router.post("/providers/me/service-areas", status_code=201)
def add_provider_service_area(payload: ServiceAreaInput, db: Session = Depends(get_db),
                              current_user: User = Depends(get_current_user)):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="پروفایل متخصص لازم است.")
    if payload.geo_unit_id is None and (payload.radius_meters is None or payload.center_latitude is None or payload.center_longitude is None):
        raise HTTPException(status_code=422, detail="یک محدوده اداری یا شعاع به‌همراه مختصات مرکز انتخاب کنید.")
    if payload.geo_unit_id:
        unit = db.get(GeoUnit, payload.geo_unit_id)
        if unit is None or not unit.is_active:
            raise HTTPException(status_code=404, detail="محدوده جغرافیایی فعال پیدا نشد.")
        duplicate = db.scalar(select(ProviderServiceArea.id).where(
            ProviderServiceArea.provider_id == provider.id,
            ProviderServiceArea.geo_unit_id == payload.geo_unit_id,
        ))
        if duplicate is not None:
            raise HTTPException(status_code=409, detail="این محدوده قبلاً برای پروفایل شما ثبت شده است.")
    item = ProviderServiceArea(provider_id=provider.id, **payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    unit = db.get(GeoUnit, item.geo_unit_id) if item.geo_unit_id else None
    return {
        "id": str(item.id),
        "geo_unit_id": str(item.geo_unit_id) if item.geo_unit_id else None,
        "geo_unit_name": unit.name if unit else None,
        "geo_unit_type": unit.unit_type if unit else None,
        "radius_meters": item.radius_meters,
        "center_latitude": item.center_latitude,
        "center_longitude": item.center_longitude,
        "is_active": item.is_active,
    }


@router.delete("/providers/me/service-areas/{area_id}", status_code=204)
def delete_provider_service_area(area_id: UUID, db: Session = Depends(get_db),
                                 current_user: User = Depends(get_current_user)):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="پروفایل متخصص لازم است.")
    item = db.get(ProviderServiceArea, area_id)
    if item is None or item.provider_id != provider.id:
        raise HTTPException(status_code=404, detail="محدوده فعالیت پیدا نشد.")
    db.delete(item)
    db.commit()
