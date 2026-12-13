from datetime import datetime, timezone
from pathlib import Path
import re
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.core import settings
from app.db import get_db
from app.models import Category, Profession, CatalogService, Order, ProviderProfile, ProviderOnboardingDraft, User, Service, Quote, ProviderReview, PortfolioItem, SupportCase
from app.schemas import AdminProviderReviewUpdate
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/admin", tags=["administration"])


def _real_provider_filter():
    return or_(ProviderProfile.bio.is_(None), ProviderProfile.bio.not_ilike("%صرفاً نمونه نمایشی سامانه فرصت%"))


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
    if payload.parent_id:
        parent = db.get(Category, payload.parent_id)
        if parent is None:
            raise HTTPException(status_code=404, detail="دسته والد پیدا نشد.")
        if parent.parent_id is not None:
            raise HTTPException(status_code=422, detail="ساختار دسته‌بندی فقط دو سطح دارد؛ سطح سوم باید به‌عنوان شغل ثبت شود.")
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
    if changes.get("parent_id"):
        parent = db.get(Category, changes["parent_id"])
        if parent is None:
            raise HTTPException(status_code=404, detail="دسته والد پیدا نشد.")
        if parent.parent_id is not None:
            raise HTTPException(status_code=422, detail="زیرگروه فقط می‌تواند زیرمجموعه دسته اصلی باشد.")
        if db.scalar(select(Category.id).where(Category.parent_id == category.id).limit(1)):
            raise HTTPException(status_code=422, detail="دسته اصلی دارای زیرگروه است و نمی‌تواند به زیرگروه تبدیل شود.")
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
    phone: str = Field(min_length=8, max_length=20, pattern=r"^\+[1-9]\d{7,14}$")
    full_name: str | None = Field(default=None, max_length=160)
    headline: str = Field(min_length=3, max_length=180)
    bio: str | None = Field(default=None, max_length=5000)


class AdminProviderUpdate(BaseModel):
    phone: str | None = Field(default=None, min_length=8, max_length=20, pattern=r"^\+[1-9]\d{7,14}$")
    full_name: str | None = Field(default=None, max_length=160)
    profession_id: UUID | None = None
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
    has_professions = db.scalar(select(Profession.id).where(Profession.category_id == category.id).limit(1))
    has_orders = db.scalar(select(Order.id).where(Order.category_id == category.id).limit(1))
    if has_children or has_services or has_professions or has_orders:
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
    user = db.scalar(select(User).where(User.phone == payload.phone))
    if user is not None:
        raise HTTPException(status_code=409, detail="A user with this phone number already exists.")
    user = User(phone=payload.phone, full_name=payload.full_name, role="provider")
    db.add(user)
    db.flush()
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
    user = db.get(User, profile.user_id)
    if "phone" in changes:
        new_phone = changes.pop("phone")
        if new_phone and db.scalar(select(User.id).where(User.phone == new_phone, User.id != profile.user_id)):
            raise HTTPException(status_code=409, detail="A user with this phone number already exists.")
        if user is not None:
            user.phone = new_phone
    if "full_name" in changes:
        new_name = changes.pop("full_name")
        if user is not None:
            user.full_name = new_name
    if "profession_id" in changes and changes["profession_id"] is not None:
        profession = db.get(Profession, changes["profession_id"])
        if profession is None:
            raise HTTPException(status_code=404, detail="Profession not found.")
    for field, value in changes.items():
        setattr(profile, field, value)
    db.commit()
    db.refresh(profile)
    if user is not None:
        db.refresh(user)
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
    verification_status: str = Query(default="all", pattern=r"^(all|pending|approved|rejected)$"),
    q: str | None = Query(default=None, min_length=1, max_length=100),
    category_id: UUID | None = None,
    profession_id: UUID | None = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    query = (
        select(
            ProviderProfile, User.phone, User.full_name,
            Profession.title, Profession.category_id, Category.title,
        )
        .join(User, User.id == ProviderProfile.user_id)
        .outerjoin(Profession, Profession.id == ProviderProfile.profession_id)
        .outerjoin(Category, Category.id == Profession.category_id)
        .where(_real_provider_filter())
    )
    if verification_status != "all":
        query = query.where(ProviderProfile.verification_status == verification_status)
    if category_id is not None:
        query = query.where(Profession.category_id == category_id)
    if profession_id is not None:
        query = query.where(ProviderProfile.profession_id == profession_id)
    if q:
        term = f"%{q.strip()}%"
        query = query.where(or_(
            User.full_name.ilike(term),
            User.phone.ilike(term),
            ProviderProfile.headline.ilike(term),
            ProviderProfile.bio.ilike(term),
            Profession.title.ilike(term),
        ))
    rows = db.execute(query.order_by(ProviderProfile.created_at.asc()).limit(100)).all()
    user_ids = [profile.user_id for profile, *_ in rows]
    drafts = db.scalars(
        select(ProviderOnboardingDraft).where(ProviderOnboardingDraft.user_id.in_(user_ids))
    ).all() if user_ids else []
    drafts_by_user = {draft.user_id: draft for draft in drafts}
    items = []
    for profile, phone, full_name, profession_title, profession_category_id, category_title in rows:
        draft = drafts_by_user.get(profile.user_id)
        documents = (draft.data or {}).get("documents") or {} if draft else {}
        private_root = Path(settings.media_root).parent / "private_onboarding"
        def document_available(kind: str) -> bool:
            file_name = documents.get(kind)
            return (
                isinstance(file_name, str)
                and re.fullmatch(r"[a-f0-9]{32}\.(?:jpg|png|webp)", file_name) is not None
                and (private_root / file_name).is_file()
            )
        items.append({
            "id": str(profile.id),
            "user_id": str(profile.user_id),
            "phone": phone,
            "full_name": full_name,
            "headline": profile.headline,
            "bio": profile.bio,
            "profession_id": str(profile.profession_id) if profile.profession_id else None,
            "profession_title": profession_title,
            "category_id": str(profession_category_id) if profession_category_id else None,
            "category_title": category_title,
            "verification_status": profile.verification_status,
            "is_accepting_orders": profile.is_accepting_orders,
            "can_approve_without_documents": settings.environment == "staging",
            "documents": {
                "national_id": document_available("national_id"),
                "selfie": document_available("selfie"),
            },
            "created_at": profile.created_at,
        })
    return {
        "items": items, "status": verification_status, "limit": 100,
        "filters": {"category_id": str(category_id) if category_id else None,
                    "profession_id": str(profession_id) if profession_id else None, "q": q},
    }


@router.get("/providers/{provider_id}/documents/{kind}")
def get_provider_verification_document(
    provider_id: UUID,
    kind: str,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    if kind not in {"national_id", "selfie"}:
        raise HTTPException(status_code=404, detail="مدرک موردنظر پیدا نشد.")
    profile = db.get(ProviderProfile, provider_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider profile not found.")
    draft = db.scalar(select(ProviderOnboardingDraft).where(
        ProviderOnboardingDraft.user_id == profile.user_id
    ))
    documents = (draft.data or {}).get("documents") or {} if draft else {}
    file_name = documents.get(kind)
    if not isinstance(file_name, str) or not re.fullmatch(r"[a-f0-9]{32}\.(?:jpg|png|webp)", file_name):
        raise HTTPException(status_code=404, detail="مدرک بارگذاری نشده است.")
    private_root = Path(settings.media_root).parent / "private_onboarding"
    file_path = private_root / file_name
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="فایل مدرک در دسترس نیست.")
    media_type = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}[file_path.suffix]
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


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

    if payload.verification_status == "approved" and settings.environment != "staging":
        draft = db.scalar(select(ProviderOnboardingDraft).where(
            ProviderOnboardingDraft.user_id == profile.user_id
        ))
        documents = (draft.data or {}).get("documents") or {} if draft else {}
        private_root = Path(settings.media_root).parent / "private_onboarding"
        for kind in ("national_id", "selfie"):
            file_name = documents.get(kind)
            if (
                not isinstance(file_name, str)
                or not re.fullmatch(r"[a-f0-9]{32}\.(?:jpg|png|webp)", file_name)
                or not (private_root / file_name).is_file()
            ):
                raise HTTPException(status_code=409, detail="برای تأیید متخصص، تصویر کارت ملی و عکس چهره باید موجود و قابل مشاهده باشند.")


    profile.verification_status = payload.verification_status
    profile.is_verified = payload.verification_status == "approved"
    if payload.verification_status == "rejected":
        profile.is_accepting_orders = False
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
    order_ids = [order.id for order, _ in rows]
    cases = db.scalars(select(SupportCase).where(SupportCase.order_id.in_(order_ids)).order_by(SupportCase.updated_at.desc())).all() if order_ids else []
    cases_by_order: dict = {}
    for case in cases:
        cases_by_order.setdefault(case.order_id, []).append({
            "id": str(case.id), "subject": case.subject, "status": case.status,
            "priority": case.priority, "assigned_to_user_id": str(case.assigned_to_user_id) if case.assigned_to_user_id else None,
            "created_at": case.created_at, "updated_at": case.updated_at,
        })
    return {"items": [{
        "id": str(order.id), "customer_phone": phone, "title": order.title,
        "description": order.description, "status": order.status,
        "request_mode": order.request_mode, "scheduled_at": order.scheduled_at,
        "agreed_price_rial": order.agreed_price_rial,
        "target_provider_id": str(order.target_provider_id) if order.target_provider_id else None,
        "assigned_provider_id": str(order.assigned_provider_id) if order.assigned_provider_id else None,
        "location_latitude": order.location_latitude,
        "location_longitude": order.location_longitude,
        "support_cases": cases_by_order.get(order.id, []),
        "created_at": order.created_at,
    } for order, phone in rows]}




class AdminCustomerCreate(BaseModel):
    phone: str = Field(min_length=8, max_length=20, pattern=r"^\+[1-9]\d{7,14}$")
    full_name: str | None = Field(default=None, max_length=160)


class AdminCustomerUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=160)


class AdminOrderCreate(BaseModel):
    customer_id: UUID
    category_id: UUID
    title: str = Field(min_length=4, max_length=180)
    description: str | None = Field(default=None, max_length=10000)
    request_mode: str = Field(default="marketplace", pattern=r"^(marketplace|immediate|selected|scheduled)$")


class AdminOrderUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=4, max_length=180)
    description: str | None = Field(default=None, max_length=10000)
    status: str | None = Field(default=None, pattern=r"^(draft|open|quoted|accepted|in_progress|completed|cancelled|disputed)$")
    agreed_price_rial: int | None = Field(default=None, ge=0, le=9_000_000_000_000_000)


@router.post("/customers", status_code=201)
def admin_create_customer(payload: AdminCustomerCreate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    if db.scalar(select(User.id).where(User.phone == payload.phone)):
        raise HTTPException(status_code=409, detail="A user with this phone number already exists.")
    customer = User(phone=payload.phone, full_name=payload.full_name, role="customer")
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return {"id": str(customer.id), "phone": customer.phone, "full_name": customer.full_name,
            "orders_count": 0, "created_at": customer.created_at, "is_active": customer.is_active}


@router.patch("/customers/{customer_id}")
def admin_update_customer(customer_id: UUID, payload: AdminCustomerUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    customer = db.get(User, customer_id)
    if customer is None or customer.role != "customer":
        raise HTTPException(status_code=404, detail="Customer not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(customer, field, value)
    db.commit()
    db.refresh(customer)
    count = db.scalar(select(func.count(Order.id)).where(Order.customer_id == customer.id)) or 0
    return {"id": str(customer.id), "phone": customer.phone, "full_name": customer.full_name,
            "orders_count": count, "created_at": customer.created_at, "is_active": customer.is_active}


@router.delete("/customers/{customer_id}", status_code=204)
def admin_delete_customer(customer_id: UUID, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    customer = db.get(User, customer_id)
    if customer is None or customer.role != "customer":
        raise HTTPException(status_code=404, detail="Customer not found.")
    has_orders = db.scalar(select(Order.id).where(Order.customer_id == customer.id).limit(1))
    if has_orders:
        raise HTTPException(status_code=409, detail="Customer has order history and cannot be deleted.")
    db.delete(customer)
    db.commit()


@router.post("/orders", status_code=201)
def admin_create_order(payload: AdminOrderCreate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    customer = db.get(User, payload.customer_id)
    category = db.get(Category, payload.category_id)
    if customer is None or customer.role != "customer":
        raise HTTPException(status_code=404, detail="Customer not found.")
    if category is None:
        raise HTTPException(status_code=404, detail="Category not found.")
    order = Order(customer_id=customer.id, category_id=category.id, title=payload.title,
                  description=payload.description, request_mode=payload.request_mode, status="open")
    db.add(order)
    db.commit()
    db.refresh(order)
    return {"id": str(order.id), "customer_phone": customer.phone, "title": order.title,
            "description": order.description, "status": order.status, "request_mode": order.request_mode,
            "scheduled_at": order.scheduled_at, "agreed_price_rial": order.agreed_price_rial,
            "target_provider_id": None, "assigned_provider_id": None,
            "location_latitude": None, "location_longitude": None, "created_at": order.created_at}


@router.patch("/orders/{order_id}")
def admin_update_order(order_id: UUID, payload: AdminOrderUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(order, field, value)
    db.commit()
    db.refresh(order)
    customer = db.get(User, order.customer_id)
    return {"id": str(order.id), "customer_phone": customer.phone if customer else None, "title": order.title,
            "description": order.description, "status": order.status, "request_mode": order.request_mode,
            "scheduled_at": order.scheduled_at, "agreed_price_rial": order.agreed_price_rial,
            "target_provider_id": str(order.target_provider_id) if order.target_provider_id else None,
            "assigned_provider_id": str(order.assigned_provider_id) if order.assigned_provider_id else None,
            "location_latitude": order.location_latitude, "location_longitude": order.location_longitude,
            "created_at": order.created_at}


@router.delete("/orders/{order_id}", status_code=204)
def admin_delete_order(order_id: UUID, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    has_quotes = db.scalar(select(Quote.id).where(Quote.order_id == order.id).limit(1))
    has_reviews = db.scalar(select(ProviderReview.id).where(ProviderReview.order_id == order.id).limit(1))
    if has_quotes or has_reviews:
        raise HTTPException(status_code=409, detail="Order has quotes or reviews and cannot be deleted.")
    db.delete(order)
    db.commit()


@router.get("/overview")
def admin_overview(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    return {
        "orders_total": db.scalar(select(func.count(Order.id))) or 0,
        "orders_open": db.scalar(select(func.count(Order.id)).where(Order.status.in_(["open", "quoted"]))) or 0,
        "orders_in_progress": db.scalar(select(func.count(Order.id)).where(Order.status == "in_progress")) or 0,
        "orders_completed": db.scalar(select(func.count(Order.id)).where(Order.status == "completed")) or 0,
        "providers_total": db.scalar(select(func.count(ProviderProfile.id)).where(_real_provider_filter())) or 0,
        "providers_pending": db.scalar(select(func.count(ProviderProfile.id)).where(ProviderProfile.verification_status == "pending", _real_provider_filter())) or 0,
        "customers_total": db.scalar(select(func.count(User.id)).where(User.role == "customer")) or 0,
    }



# Four-level taxonomy administration: category -> subcategory -> profession -> catalog service.
class TaxonomyCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    slug: str = Field(min_length=2, max_length=200, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=4000)
    parent_id: UUID | None = None
    sort_order: int = 0


class TaxonomyUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    slug: str | None = Field(default=None, min_length=2, max_length=200, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=4000)
    parent_id: UUID | None = None
    sort_order: int | None = None
    is_active: bool | None = None


def _taxonomy_item(row, parent_key: str | None = None) -> dict:
    result = {
        "id": str(row.id), "title": row.title, "slug": row.slug,
        "description": row.description, "is_active": row.is_active,
        "sort_order": row.sort_order,
    }
    if parent_key:
        result[parent_key] = str(getattr(row, parent_key)) if getattr(row, parent_key) else None
    return result


@router.get("/taxonomy")
def admin_taxonomy(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    categories = db.scalars(select(Category).order_by(Category.sort_order, Category.title)).all()
    professions = db.scalars(select(Profession).order_by(Profession.sort_order, Profession.title)).all()
    services = db.scalars(select(CatalogService).order_by(CatalogService.sort_order, CatalogService.title)).all()
    return {
        "categories": [_taxonomy_item(x, "parent_id") for x in categories],
        "professions": [_taxonomy_item(x, "category_id") for x in professions],
        "services": [_taxonomy_item(x, "profession_id") for x in services],
    }


@router.post("/professions", status_code=201)
def create_profession(payload: TaxonomyCreate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    if payload.parent_id is None:
        raise HTTPException(status_code=422, detail="برای ثبت شغل، زیرگروه را انتخاب کنید.")
    parent = db.get(Category, payload.parent_id)
    if parent is None or parent.parent_id is None:
        raise HTTPException(status_code=422, detail="شغل باید زیرمجموعه یک زیرگروه باشد.")
    row = Profession(category_id=parent.id, title=payload.title, slug=payload.slug,
                     description=payload.description, sort_order=payload.sort_order)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="شناسه انگلیسی این شغل قبلاً استفاده شده است.")
    db.refresh(row)
    return _taxonomy_item(row, "category_id")


@router.patch("/professions/{row_id}")
def update_profession(row_id: UUID, payload: TaxonomyUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    row = db.get(Profession, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="شغل پیدا نشد.")
    changes = payload.model_dump(exclude_unset=True)
    if "parent_id" in changes:
        parent_id = changes.pop("parent_id")
        parent = db.get(Category, parent_id) if parent_id else None
        if parent is None or parent.parent_id is None:
            raise HTTPException(status_code=422, detail="شغل باید به یک زیرگروه متصل باشد.")
        row.category_id = parent.id
    for key, value in changes.items():
        setattr(row, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="شناسه انگلیسی تکراری است.")
    db.refresh(row)
    return _taxonomy_item(row, "category_id")


@router.delete("/professions/{row_id}", status_code=204)
def delete_profession(row_id: UUID, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    row = db.get(Profession, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="شغل پیدا نشد.")
    if db.scalar(select(CatalogService.id).where(CatalogService.profession_id == row.id).limit(1)):
        raise HTTPException(status_code=409, detail="ابتدا خدمات وابسته را منتقل یا حذف کنید.")
    db.delete(row)
    db.commit()


@router.post("/catalog-services", status_code=201)
def create_catalog_service(payload: TaxonomyCreate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    if payload.parent_id is None or db.get(Profession, payload.parent_id) is None:
        raise HTTPException(status_code=422, detail="برای ثبت خدمت، شغل مربوط را انتخاب کنید.")
    row = CatalogService(profession_id=payload.parent_id, title=payload.title, slug=payload.slug,
                         description=payload.description, sort_order=payload.sort_order)
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="شناسه انگلیسی این خدمت قبلاً استفاده شده است.")
    db.refresh(row)
    return _taxonomy_item(row, "profession_id")


@router.patch("/catalog-services/{row_id}")
def update_catalog_service(row_id: UUID, payload: TaxonomyUpdate, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    row = db.get(CatalogService, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="خدمت پیدا نشد.")
    changes = payload.model_dump(exclude_unset=True)
    if "parent_id" in changes:
        parent_id = changes.pop("parent_id")
        if parent_id is None or db.get(Profession, parent_id) is None:
            raise HTTPException(status_code=422, detail="خدمت باید به یک شغل متصل باشد.")
        row.profession_id = parent_id
    for key, value in changes.items():
        setattr(row, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="شناسه انگلیسی تکراری است.")
    db.refresh(row)
    return _taxonomy_item(row, "profession_id")


@router.delete("/catalog-services/{row_id}", status_code=204)
def delete_catalog_service(row_id: UUID, db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    row = db.get(CatalogService, row_id)
    if row is None:
        raise HTTPException(status_code=404, detail="خدمت پیدا نشد.")
    if db.scalar(select(Order.id).where(Order.taxonomy_service_id == row.id).limit(1)):
        raise HTTPException(status_code=409, detail="این خدمت در سفارش‌های ثبت‌شده استفاده شده و قابل حذف نیست.")
    db.delete(row)
    db.commit()
