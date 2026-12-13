from pathlib import Path
from datetime import datetime, timedelta, timezone
import re
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core import settings
from app.db import get_db
from app.models import CatalogService, Category, Profession, Order, PortfolioItem, ProviderOnboardingDraft, ProviderProfile, ProviderReview, ProviderViolation, ProviderLiveLocation, Quote, Service, User
from app.schemas import (
    OrderRead, ProviderAvailabilityUpdate, PortfolioItemUpdate, ProviderProfileCreate, ProviderProfileRead, ProviderReviewCreate, ProviderReviewRead, ServiceCreate, ServiceRead, ServiceStatusUpdate,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["providers-and-services"])


class ProviderOnboardingSave(BaseModel):
    current_step: int = Field(ge=0, le=5)
    data: dict[str, Any] = Field(default_factory=dict)


class ProviderProfessionUpdate(BaseModel):
    profession_id: UUID


def _onboarding_payload(draft: ProviderOnboardingDraft | None) -> dict:
    if draft is None:
        return {"current_step": 0, "data": {}, "status": "draft"}
    return {
        "current_step": draft.current_step,
        "data": draft.data or {},
        "status": draft.status,
        "updated_at": draft.updated_at,
    }


@router.get("/providers/me/onboarding")
def get_provider_onboarding(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    draft = db.scalar(select(ProviderOnboardingDraft).where(ProviderOnboardingDraft.user_id == current_user.id))
    return _onboarding_payload(draft)


@router.put("/providers/me/onboarding")
def save_provider_onboarding(
    payload: ProviderOnboardingSave,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    draft = db.scalar(select(ProviderOnboardingDraft).where(ProviderOnboardingDraft.user_id == current_user.id).with_for_update())
    if draft is not None and draft.status == "submitted":
        raise HTTPException(status_code=409, detail="درخواست همکاری شما قبلاً ثبت شده است.")
    if draft is None:
        draft = ProviderOnboardingDraft(user_id=current_user.id, current_step=payload.current_step, data=payload.data)
        db.add(draft)
    else:
        existing_data = dict(draft.data or {})
        existing_documents = dict(existing_data.get("documents") or {})
        merged_data = {**existing_data, **payload.data}
        # Document filenames are server-managed by the upload endpoint; never replace
        # them with the browser's boolean display flags during a later wizard save.
        if existing_documents:
            merged_data["documents"] = existing_documents
        else:
            merged_data.pop("documents", None)
        draft.current_step = payload.current_step
        draft.data = merged_data
    db.commit()
    db.refresh(draft)
    return _onboarding_payload(draft)


_MAX_ONBOARDING_DOCUMENT_BYTES = 8 * 1024 * 1024


@router.post("/providers/me/onboarding/document")
async def upload_provider_onboarding_document(
    kind: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if kind not in {"national_id", "selfie"}:
        raise HTTPException(status_code=422, detail="نوع مدرک پشتیبانی نمی‌شود.")
    content = await file.read(_MAX_ONBOARDING_DOCUMENT_BYTES + 1)
    if not content or len(content) > _MAX_ONBOARDING_DOCUMENT_BYTES:
        raise HTTPException(status_code=413, detail="حجم فایل باید کمتر از ۸ مگابایت باشد.")
    if content.startswith(bytes([255, 216, 255])):
        extension = ".jpg"
    elif content.startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10])):
        extension = ".png"
    elif len(content) >= 12 and content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        extension = ".webp"
    else:
        raise HTTPException(status_code=415, detail="فقط تصویر JPEG، PNG یا WebP پذیرفته می‌شود.")
    draft = db.scalar(select(ProviderOnboardingDraft).where(
        ProviderOnboardingDraft.user_id == current_user.id
    ).with_for_update())
    if draft is None:
        draft = ProviderOnboardingDraft(user_id=current_user.id, current_step=0, data={})
        db.add(draft)
        db.flush()
    if draft.status == "submitted":
        raise HTTPException(status_code=409, detail="درخواست شما قبلاً ثبت شده است.")
    private_root = Path(settings.media_root).parent / "private_onboarding"
    private_root.mkdir(parents=True, exist_ok=True)
    file_name = f"{uuid4().hex}{extension}"
    (private_root / file_name).write_bytes(content)
    data = dict(draft.data or {})
    documents = dict(data.get("documents") or {})
    documents[kind] = file_name
    data["documents"] = documents
    draft.data = data
    db.commit()
    return {"uploaded": True, "kind": kind}


@router.post("/providers/me/onboarding/submit", status_code=status.HTTP_201_CREATED)
def submit_provider_onboarding(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    draft = db.scalar(select(ProviderOnboardingDraft).where(ProviderOnboardingDraft.user_id == current_user.id).with_for_update())
    if draft is None:
        raise HTTPException(status_code=404, detail="پیش‌نویس درخواست همکاری پیدا نشد.")
    if draft.status == "submitted":
        raise HTTPException(status_code=409, detail="درخواست همکاری شما قبلاً ثبت شده است.")
    existing = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="پروفایل متخصص برای این حساب قبلاً ثبت شده است.")
    data = draft.data or {}
    headline = str(data.get("headline") or "").strip()
    bio = str(data.get("bio") or "").strip()
    if len(headline) < 3:
        raise HTTPException(status_code=422, detail="عنوان تخصص باید حداقل ۳ نویسه باشد.")
    if len(bio) > 5000:
        raise HTTPException(status_code=422, detail="توضیحات بیش از حد مجاز است.")
    profession_id_raw = data.get("profession_id")
    if not profession_id_raw:
        raise HTTPException(status_code=422, detail="انتخاب شغل از فهرست فرصت الزامی است.")
    profession = None
    if profession_id_raw:
        try:
            profession = db.get(Profession, UUID(str(profession_id_raw)))
        except (TypeError, ValueError):
            profession = None
        if profession is None or not profession.is_active:
            raise HTTPException(status_code=422, detail="شغل انتخاب‌شده معتبر یا فعال نیست.")
    national_id = str(data.get("national_id") or "").strip()
    address = str(data.get("address") or "").strip()
    postal_code = str(data.get("postal_code") or "").strip()
    if settings.environment != "staging" and (not national_id.isdigit() or len(national_id) != 10):
        raise HTTPException(status_code=422, detail="کد ملی باید ۱۰ رقم باشد.")
    if len(address) < 8 or not postal_code.isdigit() or len(postal_code) != 10:
        raise HTTPException(status_code=422, detail="نشانی و کد پستی معتبر الزامی است.")
    documents = data.get("documents") or {}
    private_root = Path(settings.media_root).parent / "private_onboarding"
    if settings.environment != "staging":
        for kind in ("national_id", "selfie"):
            file_name = documents.get(kind)
            if (
                not isinstance(file_name, str)
                or not re.fullmatch(r"[a-f0-9]{32}\.(?:jpg|png|webp)", file_name)
                or not (private_root / file_name).is_file()
            ):
                raise HTTPException(status_code=422, detail="بارگذاری تصویر کارت ملی و عکس چهره برای ثبت درخواست همکاری الزامی است.")
    full_name = str(data.get("full_name") or "").strip()
    if full_name:
        current_user.full_name = full_name[:160]
    profile = ProviderProfile(user_id=current_user.id, profession_id=profession.id if profession else None, headline=headline, bio=bio or None, is_accepting_orders=False)
    current_user.role = "provider"
    draft.status = "submitted"
    draft.current_step = max(draft.current_step, 5)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return {"status": "submitted", "provider_profile": ProviderProfileRead.model_validate(profile).model_dump(mode="json")}


@router.post("/providers/me", response_model=ProviderProfileRead, status_code=status.HTTP_201_CREATED)
def create_provider_profile(
    payload: ProviderProfileCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    existing = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Provider profile already exists.")
    profession = db.get(Profession, payload.profession_id) if payload.profession_id else None
    if payload.profession_id is not None and (profession is None or not profession.is_active):
        raise HTTPException(status_code=422, detail="Selected profession is not active.")
    profile = ProviderProfile(
        user_id=current_user.id,
        profession_id=profession.id if profession else None,
        headline=payload.headline,
        bio=payload.bio,
        is_accepting_orders=False,
    )
    current_user.role = "provider"
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/providers/me")
def get_provider_profile(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    payload = ProviderProfileRead.model_validate(profile).model_dump(mode="json")
    payload["avatar_url"] = f"/media/{profile.avatar_file_name}" if profile.avatar_file_name else None
    return payload


@router.patch("/providers/me/profession", response_model=ProviderProfileRead)
def update_provider_profession(payload: ProviderProfessionUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    profession = db.get(Profession, payload.profession_id)
    if profession is None or not profession.is_active:
        raise HTTPException(status_code=422, detail="شغل انتخاب‌شده معتبر یا فعال نیست.")
    linked_professions = db.scalars(select(CatalogService.profession_id).join(Service, Service.catalog_service_id == CatalogService.id).where(Service.provider_id == profile.id, Service.catalog_service_id.is_not(None)).distinct()).all()
    if any(linked_id != profession.id for linked_id in linked_professions):
        raise HTTPException(status_code=409, detail="برای تغییر شغل، ابتدا خدمات متصل به شغل قبلی را اصلاح کنید.")
    profile.profession_id = profession.id
    db.commit()
    db.refresh(profile)
    payload = ProviderProfileRead.model_validate(profile).model_dump(mode="json")
    payload["avatar_url"] = f"/media/{profile.avatar_file_name}" if profile.avatar_file_name else None
    return payload


@router.patch("/providers/me/availability", response_model=ProviderProfileRead)
def update_provider_availability(
    payload: ProviderAvailabilityUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    if payload.is_accepting_orders and (
        not profile.is_verified or profile.verification_status != "approved"
        or profile.is_suspended or profile.is_terminated
    ):
        raise HTTPException(status_code=403, detail="تأیید هویت و مدارک متخصص برای فعال‌کردن دریافت سفارش الزامی است.")
    profile.is_accepting_orders = payload.is_accepting_orders
    if not payload.is_accepting_orders:
        db.query(ProviderLiveLocation).filter(ProviderLiveLocation.provider_id == profile.id).delete()
    db.commit()
    db.refresh(profile)
    payload = ProviderProfileRead.model_validate(profile).model_dump(mode="json")
    payload["avatar_url"] = f"/media/{profile.avatar_file_name}" if profile.avatar_file_name else None
    return payload


@router.post("/services", response_model=ServiceRead, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None or not provider.is_verified or provider.verification_status != "approved" or not provider.is_accepting_orders:
        raise HTTPException(status_code=403, detail="پروفایل متخصص باید تأیید شده و در وضعیت پذیرش سفارش باشد.")
    category = db.get(Category, payload.category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=404, detail="Active category not found.")
    catalog_service = None
    if payload.catalog_service_id is not None:
        catalog_service = db.get(CatalogService, payload.catalog_service_id)
        if catalog_service is None or not catalog_service.is_active:
            raise HTTPException(status_code=404, detail="خدمت انتخاب‌شده در فهرست فعال نیست.")
        profession = db.get(Profession, catalog_service.profession_id)
        if profession is None or not profession.is_active or profession.category_id != category.id:
            raise HTTPException(status_code=422, detail="خدمت کاتالوگ با دسته‌بندی انتخاب‌شده هم‌خوانی ندارد.")
        if provider.profession_id != profession.id:
            raise HTTPException(status_code=422, detail="ابتدا باید شغل متناظر را در پروفایل متخصص انتخاب کنید.")
    if payload.pricing_mode == "quote" and payload.base_price_rial is not None:
        raise HTTPException(status_code=422, detail="Quote-based services cannot set a base price.")
    if payload.pricing_mode != "quote" and payload.base_price_rial is None:
        raise HTTPException(status_code=422, detail="This pricing mode requires a base price.")
    service = Service(
        provider_id=provider.id,
        category_id=category.id,
        catalog_service_id=catalog_service.id if catalog_service else None,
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
    q: str | None = Query(default=None, min_length=1, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    filters = [
        Service.is_active.is_(True),
        ProviderProfile.is_accepting_orders.is_(True),
        or_(
            ProviderProfile.is_verified.is_(True),
            ProviderProfile.bio.ilike("%صرفاً نمونه نمایشی سامانه فرصت%"),
        ),
    ]
    if category_id is not None:
        selected_category = db.get(Category, category_id)
        if selected_category is None or not selected_category.is_active:
            raise HTTPException(status_code=404, detail="Active category not found.")
        if selected_category.parent_id is None:
            child_ids = db.scalars(
                select(Category.id).where(Category.parent_id == selected_category.id, Category.is_active.is_(True))
            ).all()
            filters.append(Service.category_id.in_([selected_category.id, *child_ids]))
        else:
            filters.append(Service.category_id == category_id)
    if pricing_mode is not None:
        filters.append(Service.pricing_mode == pricing_mode)
    search_query = select(Service).join(ProviderProfile, ProviderProfile.id == Service.provider_id)
    count_query = select(func.count(Service.id)).join(ProviderProfile, ProviderProfile.id == Service.provider_id)
    if q is not None:
        term = f"%{q.strip()}%"
        search_query = search_query.join(Category, Category.id == Service.category_id).outerjoin(
            CatalogService, CatalogService.id == Service.catalog_service_id
        ).outerjoin(Profession, Profession.id == CatalogService.profession_id)
        count_query = count_query.join(Category, Category.id == Service.category_id).outerjoin(
            CatalogService, CatalogService.id == Service.catalog_service_id
        ).outerjoin(Profession, Profession.id == CatalogService.profession_id)
        filters.append(or_(
            Service.title.ilike(term),
            Service.description.ilike(term),
            Category.title.ilike(term),
            CatalogService.title.ilike(term),
            Profession.title.ilike(term),
        ))

    total = db.scalar(count_query.where(*filters)) or 0
    items = db.scalars(
        search_query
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


@router.get("/providers/{provider_id}/public")
def get_public_provider_profile(
    provider_id: UUID,
    db: Session = Depends(get_db),
):
    profile = db.get(ProviderProfile, provider_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider not found.")
    user = db.get(User, profile.user_id)
    profession = db.get(Profession, profile.profession_id) if profile.profession_id else None
    services = db.scalars(
        select(Service).where(Service.provider_id == profile.id, Service.is_active.is_(True))
        .order_by(Service.created_at.desc())
    ).all()
    review_count = db.scalar(
        select(func.count(ProviderReview.id)).where(ProviderReview.provider_id == profile.id)
    ) or 0
    average_rating = db.scalar(
        select(func.avg(ProviderReview.rating)).where(ProviderReview.provider_id == profile.id)
    )
    completed_count = db.scalar(
        select(func.count(Order.id))
        .join(Quote, Quote.order_id == Order.id)
        .where(Quote.provider_id == profile.id, Quote.status == "accepted", Order.status == "completed")
    ) or 0
    reviews = db.scalars(
        select(ProviderReview).where(ProviderReview.provider_id == profile.id)
        .order_by(ProviderReview.created_at.desc()).limit(20)
    ).all()
    return {
        "id": str(profile.id),
        "display_name": user.full_name or "متخصص فرصت",
        "headline": profile.headline,
        "profession": profession.title if profession else None,
        "profession_id": str(profession.id) if profession else None,
        "bio": profile.bio,
        "avatar_url": f"/media/{profile.avatar_file_name}" if profile.avatar_file_name else None,
        "is_verified": profile.is_verified and profile.verification_status == "approved",
        "is_demo": bool(profile.bio and "صرفاً نمونه نمایشی سامانه فرصت" in profile.bio),
        "verification_status": profile.verification_status,
        "is_accepting_orders": profile.is_accepting_orders,
        "member_since": profile.created_at,
        "completed_orders": completed_count,
        "review_count": review_count,
        "average_rating": round(float(average_rating), 2) if average_rating is not None else None,
        "customer_satisfaction_percent": round(
            100 * (db.scalar(select(func.count(ProviderReview.id)).where(
                ProviderReview.provider_id == profile.id, ProviderReview.rating >= 4
            )) or 0) / review_count
        ) if review_count else None,
        "services": [ServiceRead.model_validate(item).model_dump(mode="json") for item in services],
        "portfolio": [_portfolio_payload(item) for item in db.scalars(select(PortfolioItem).where(PortfolioItem.provider_id == profile.id).order_by(PortfolioItem.created_at.desc()).limit(60)).all()],
        "reviews": [ProviderReviewRead.model_validate(item).model_dump(mode="json") for item in reviews],
        "metrics_note": "آمار فقط از سفارش‌ها و نظرهای ثبت‌شده در فرصت محاسبه می‌شود.",
    }


@router.post("/orders/{order_id}/provider-review", response_model=ProviderReviewRead, status_code=status.HTTP_201_CREATED)
def create_provider_review(
    order_id: UUID,
    payload: ProviderReviewCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the customer can review this order.")
    if order.status != "completed":
        raise HTTPException(status_code=409, detail="Reviews are available only after order completion.")
    accepted_quote = db.scalar(select(Quote).where(
        Quote.order_id == order.id, Quote.status == "accepted"
    ))
    if accepted_quote is None:
        raise HTTPException(status_code=409, detail="The completed order has no assigned provider.")
    existing = db.scalar(select(ProviderReview).where(ProviderReview.order_id == order.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="This order has already been reviewed.")
    review = ProviderReview(
        order_id=order.id,
        provider_id=accepted_quote.provider_id,
        customer_id=current_user.id,
        rating=payload.rating,
        comment=payload.comment.strip(),
    )
    db.add(review)
    db.flush()
    profile = db.get(ProviderProfile, accepted_quote.provider_id)
    average_rating = db.scalar(select(func.avg(ProviderReview.rating)).where(ProviderReview.provider_id == accepted_quote.provider_id))
    if profile is not None and average_rating is not None:
        profile.performance_score = round(float(average_rating) * 20, 2)
        profile.provider_tier = "diamond" if profile.performance_score >= 90 else "gold" if profile.performance_score >= 80 else "silver" if profile.performance_score >= 65 else "standard"
    db.commit()
    db.refresh(review)
    return review


@router.get("/orders/{order_id}/provider-review", response_model=ProviderReviewRead | None)
def get_customer_order_review(
    order_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the customer can view this order review.")
    return db.scalar(select(ProviderReview).where(
        ProviderReview.order_id == order.id,
        ProviderReview.customer_id == current_user.id,
    ))


_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_VIDEO_BYTES = 80 * 1024 * 1024
_MAX_PORTFOLIO_ITEMS = 60


def _portfolio_payload(item: PortfolioItem) -> dict:
    return {
        "id": str(item.id),
        "title": item.title,
        "description": item.description,
        "category": item.category,
        "media_type": item.media_type,
        "mime_type": item.mime_type,
        "file_size_bytes": item.file_size_bytes,
        "url": f"/media/{item.file_name}",
        "created_at": item.created_at,
    }


def _detect_portfolio_media(data: bytes) -> tuple[str, str] | None:
    # Validate file signatures rather than trusting a browser-supplied MIME type.
    if data.startswith(bytes([255, 216, 255])):
        return ("image", "image/jpeg")
    if data.startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10])):
        return ("image", "image/png")
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return ("image", "image/webp")
    if len(data) >= 12 and data[4:8] == b"ftyp":
        return ("video", "video/mp4")
    if data.startswith(bytes([26, 69, 223, 163])):
        return ("video", "video/webm")
    return None


@router.post("/providers/me/avatar")
async def upload_provider_avatar(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="ابتدا پروفایل متخصص را ایجاد کنید.")
    data = await file.read(_MAX_IMAGE_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail="تصویر خالی است.")
    if len(data) > _MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="حجم تصویر باید حداکثر ۱۰ مگابایت باشد.")
    detected = _detect_portfolio_media(data)
    if detected is None or detected[0] != "image":
        raise HTTPException(status_code=415, detail="فقط تصویر JPEG، PNG یا WebP پذیرفته می‌شود.")
    extension = { "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp" }[detected[1]]
    file_name = f"{uuid4().hex}{extension}"
    media_root = Path(settings.media_root)
    media_root.mkdir(parents=True, exist_ok=True)
    (media_root / file_name).write_bytes(data)
    old_file = provider.avatar_file_name
    provider.avatar_file_name = file_name
    db.commit()
    if old_file:
        (media_root / old_file).unlink(missing_ok=True)
    return {"avatar_url": f"/media/{file_name}", "uploaded": True}


@router.get("/providers/me/portfolio")
def list_my_portfolio(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="A provider profile is required.")
    items = db.scalars(
        select(PortfolioItem).where(PortfolioItem.provider_id == provider.id)
        .order_by(PortfolioItem.created_at.desc())
    ).all()
    return {"items": [_portfolio_payload(item) for item in items]}


@router.post("/providers/me/portfolio", status_code=status.HTTP_201_CREATED)
async def upload_portfolio_item(
    title: str = Form(min_length=2, max_length=180),
    category: str = Form(default="سایر", min_length=2, max_length=80),
    description: str | None = Form(default=None, max_length=4000),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="A provider profile is required.")
    current_count = db.scalar(select(func.count(PortfolioItem.id)).where(PortfolioItem.provider_id == provider.id)) or 0
    if current_count >= _MAX_PORTFOLIO_ITEMS:
        raise HTTPException(status_code=409, detail="Portfolio item limit reached.")
    data = await file.read(_MAX_VIDEO_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")
    detected = _detect_portfolio_media(data)
    if detected is None:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, WebP, MP4 and WebM files are supported.")
    media_type, mime_type = detected
    limit = _MAX_IMAGE_BYTES if media_type == "image" else _MAX_VIDEO_BYTES
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"File exceeds the {limit // (1024 * 1024)} MB limit.")
    extension = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
                 "video/mp4": ".mp4", "video/webm": ".webm"}[mime_type]
    file_name = f"{uuid4().hex}{extension}"
    media_root = Path(settings.media_root)
    media_root.mkdir(parents=True, exist_ok=True)
    target = media_root / file_name
    try:
        target.write_bytes(data)
        item = PortfolioItem(
            provider_id=provider.id,
            title=title.strip(),
            description=description.strip() if description and description.strip() else None,
            category=category.strip(),
            media_type=media_type,
            file_name=file_name,
            mime_type=mime_type,
            file_size_bytes=len(data),
        )
        db.add(item)
        db.commit()
        db.refresh(item)
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        raise
    finally:
        await file.close()
    return _portfolio_payload(item)


@router.patch("/providers/me/portfolio/{item_id}")
def update_portfolio_item(
    item_id: UUID,
    payload: PortfolioItemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    item = db.get(PortfolioItem, item_id)
    if provider is None or item is None:
        raise HTTPException(status_code=404, detail="Portfolio item not found.")
    if item.provider_id != provider.id:
        raise HTTPException(status_code=403, detail="You can only manage your own portfolio.")
    for field in ("title", "description", "category"):
        value = getattr(payload, field)
        if value is not None:
            setattr(item, field, value.strip() if value else None)
    db.commit()
    db.refresh(item)
    return _portfolio_payload(item)


@router.delete("/providers/me/portfolio/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_portfolio_item(
    item_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    item = db.get(PortfolioItem, item_id)
    if provider is None or item is None:
        raise HTTPException(status_code=404, detail="Portfolio item not found.")
    if item.provider_id != provider.id:
        raise HTTPException(status_code=403, detail="You can only manage your own portfolio.")
    file_path = Path(settings.media_root) / item.file_name
    db.delete(item)
    db.commit()
    file_path.unlink(missing_ok=True)


@router.get("/providers/me/services")
def list_my_services(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="A provider profile is required.")
    items = db.scalars(select(Service).where(Service.provider_id == provider.id).order_by(Service.created_at.desc())).all()
    return {"items": [ServiceRead.model_validate(item).model_dump(mode="json") for item in items]}


@router.get("/provider/orders/assigned")
def list_assigned_provider_orders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if provider is None:
        raise HTTPException(status_code=403, detail="A provider profile is required.")
    items = db.scalars(
        select(Order).where(
            Order.assigned_provider_id == provider.id,
            Order.status.in_(["accepted", "in_progress", "completed", "disputed"]),
        ).order_by(Order.updated_at.desc()).limit(100)
    ).all()
    return {"items": [OrderRead.model_validate(item).model_dump(mode="json") for item in items]}


@router.get("/providers")
def list_public_providers(
    q: str | None = Query(default=None, min_length=1, max_length=100),
    profession_id: UUID | None = None,
    category_id: UUID | None = None,
    catalog_service_id: UUID | None = None,
    min_rating: float = Query(default=0, ge=0, le=5),
    sort: str = Query(default="recommended", pattern=r"^(recommended|newest|rating|reviews)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=48),
    db: Session = Depends(get_db),
):
    """Public, paginated provider discovery with server-side filters and real review metrics."""
    average_rating_expr = (
        select(func.avg(ProviderReview.rating))
        .where(ProviderReview.provider_id == ProviderProfile.id)
        .correlate(ProviderProfile)
        .scalar_subquery()
    )
    review_count_expr = (
        select(func.count(ProviderReview.id))
        .where(ProviderReview.provider_id == ProviderProfile.id)
        .correlate(ProviderProfile)
        .scalar_subquery()
    )
    services_count_expr = (
        select(func.count(Service.id))
        .where(Service.provider_id == ProviderProfile.id, Service.is_active.is_(True))
        .correlate(ProviderProfile)
        .scalar_subquery()
    )
    filters = [
        (ProviderProfile.is_verified.is_(True) | ProviderProfile.bio.ilike("%صرفاً نمونه نمایشی سامانه فرصت%")),
        ProviderProfile.is_suspended.is_(False),
        ProviderProfile.is_terminated.is_(False),
    ]
    query = (
        select(ProviderProfile, User.full_name, Profession.title,
               average_rating_expr.label("average_rating"),
               review_count_expr.label("review_count"),
               services_count_expr.label("services_count"))
        .join(User, User.id == ProviderProfile.user_id)
        .outerjoin(Profession, Profession.id == ProviderProfile.profession_id)
        .where(*filters)
    )
    if q:
        term = f"%{q.strip()}%"
        query = query.where(or_(
            ProviderProfile.headline.ilike(term),
            ProviderProfile.bio.ilike(term),
            User.full_name.ilike(term),
            Profession.title.ilike(term),
            select(Service.id).outerjoin(CatalogService, CatalogService.id == Service.catalog_service_id)
                .where(Service.provider_id == ProviderProfile.id, Service.is_active.is_(True),
                       or_(Service.title.ilike(term), CatalogService.title.ilike(term))).exists(),
        ))
    if catalog_service_id is not None:
        query = query.where(select(Service.id).where(
            Service.provider_id == ProviderProfile.id,
            Service.catalog_service_id == catalog_service_id,
            Service.is_active.is_(True),
        ).exists())
    if profession_id is not None:
        provider_has_profession_service = select(Service.id).join(
            CatalogService, CatalogService.id == Service.catalog_service_id
        ).where(
            Service.provider_id == ProviderProfile.id,
            Service.is_active.is_(True),
            CatalogService.profession_id == profession_id,
        ).exists()
        query = query.where(or_(ProviderProfile.profession_id == profession_id, provider_has_profession_service))
    if category_id is not None:
        selected_category = db.get(Category, category_id)
        if selected_category is None or not selected_category.is_active:
            raise HTTPException(status_code=404, detail="Active category not found.")
        if selected_category.parent_id is None:
            child_ids = db.scalars(
                select(Category.id).where(Category.parent_id == selected_category.id, Category.is_active.is_(True))
            ).all()
            matching_category_ids = [selected_category.id, *child_ids]
        else:
            matching_category_ids = [category_id]
        provider_has_category_service = select(Service.id).where(
            Service.provider_id == ProviderProfile.id,
            Service.is_active.is_(True),
            Service.category_id.in_(matching_category_ids),
        ).exists()
        query = query.where(or_(Profession.category_id.in_(matching_category_ids), provider_has_category_service))
    if min_rating > 0:
        query = query.where(average_rating_expr >= min_rating)
    total_query = select(func.count()).select_from(query.subquery())
    total = db.scalar(total_query) or 0
    if sort == "rating":
        query = query.order_by(average_rating_expr.desc().nullslast(), review_count_expr.desc())
    elif sort == "reviews":
        query = query.order_by(review_count_expr.desc(), average_rating_expr.desc().nullslast())
    elif sort == "newest":
        query = query.order_by(ProviderProfile.created_at.desc())
    else:
        query = query.order_by(
            average_rating_expr.desc().nullslast(),
            review_count_expr.desc(),
            ProviderProfile.created_at.desc(),
        )
    rows = db.execute(query.offset((page - 1) * page_size).limit(page_size)).all()
    result = []
    for profile, full_name, profession_title, average_rating, review_count, services_count in rows:
        result.append({
            "id": str(profile.id),
            "display_name": full_name or "متخصص فرصت",
            "headline": profile.headline,
            "profession": profession_title,
            "bio": profile.bio,
            "avatar_url": f"/media/{profile.avatar_file_name}" if profile.avatar_file_name else None,
            "is_verified": profile.is_verified and profile.verification_status == "approved",
            "is_demo": bool(profile.bio and "صرفاً نمونه نمایشی سامانه فرصت" in profile.bio),
            "member_since": profile.created_at,
            "services_count": int(services_count or 0),
            "review_count": int(review_count or 0),
            "average_rating": round(float(average_rating), 2) if average_rating is not None else None,
        })
    return {"items": result, "total": total, "page": page, "page_size": page_size}



class LiveLocationUpdate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    accuracy_meters: float | None = Field(default=None, ge=0, le=10000)
    consented: bool


@router.put("/providers/me/live-location")
def update_provider_live_location(
    payload: LiveLocationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="پروفایل متخصص پیدا نشد.")
    if not payload.consented:
        existing = db.get(ProviderLiveLocation, profile.id)
        if existing is not None:
            existing.consented = False
            existing.expires_at = datetime.now(timezone.utc)
            db.commit()
        return {"tracking": False, "message": "اشتراک موقعیت مکانی متوقف شد."}
    if not profile.is_verified or profile.verification_status != "approved" or profile.is_suspended or profile.is_terminated:
        raise HTTPException(status_code=403, detail="فقط متخصص تأییدشده و بدون محدودیت می‌تواند موقعیت آنلاین ثبت کند.")
    if not profile.is_accepting_orders:
        raise HTTPException(status_code=409, detail="ابتدا وضعیت دریافت سفارش را فعال کنید.")
    now = datetime.now(timezone.utc)
    location = db.get(ProviderLiveLocation, profile.id)
    if location is None:
        location = ProviderLiveLocation(provider_id=profile.id, latitude=payload.latitude,
            longitude=payload.longitude, accuracy_meters=payload.accuracy_meters,
            consented=True, expires_at=now + timedelta(minutes=3))
        db.add(location)
    else:
        location.latitude = payload.latitude
        location.longitude = payload.longitude
        location.accuracy_meters = payload.accuracy_meters
        location.consented = True
        location.expires_at = now + timedelta(minutes=3)
    db.commit()
    return {"tracking": True, "expires_at": location.expires_at,
        "message": "موقعیت فقط برای تطبیق درخواست‌های نزدیک و تا سه دقیقه معتبر است."}


@router.delete("/providers/me/live-location")
def stop_provider_live_location(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="پروفایل متخصص پیدا نشد.")
    location = db.get(ProviderLiveLocation, profile.id)
    if location is not None:
        location.consented = False
        location.expires_at = datetime.now(timezone.utc)
        db.commit()
    return {"tracking": False}


class ProviderViolationAppeal(BaseModel):
    reason: str = Field(min_length=20, max_length=3000)


@router.post("/providers/me/violations/{violation_id}/appeal")
def appeal_provider_violation(
    violation_id: UUID,
    payload: ProviderViolationAppeal,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    profile = db.scalar(select(ProviderProfile).where(ProviderProfile.user_id == current_user.id))
    if profile is None:
        raise HTTPException(status_code=404, detail="پروفایل متخصص پیدا نشد.")
    item = db.scalar(select(ProviderViolation).where(
        ProviderViolation.id == violation_id, ProviderViolation.provider_id == profile.id
    ).with_for_update())
    if item is None:
        raise HTTPException(status_code=404, detail="پرونده تخلف پیدا نشد.")
    if item.status != "confirmed":
        raise HTTPException(status_code=409, detail="فقط تخلف تأییدشده قابل اعتراض است.")
    created = item.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - created > timedelta(days=7):
        raise HTTPException(status_code=409, detail="مهلت هفت‌روزه ثبت اعتراض به پایان رسیده است.")
    item.status = "appealed"
    item.appeal_reason = payload.reason.strip()
    db.commit()
    return {"id": str(item.id), "status": item.status,
        "message": "اعتراض ثبت شد و برای بازبینی مدیر ارسال شد."}
