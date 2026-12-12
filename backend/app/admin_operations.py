from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base, get_db
from app.models import Order, ProviderProfile, User
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/admin", tags=["administration-operations"])


class PlatformSetting(Base):
    __tablename__ = "platform_settings"
    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_by_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ContentEntry(Base):
    __tablename__ = "content_entries"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(160), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_published: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor_user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(80), nullable=False)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required.")
    return user


def audit(db: Session, admin: User, action: str, target_type: str, target_id: str, reason: str, details: dict):
    db.add(AdminAuditLog(actor_user_id=admin.id, action=action, target_type=target_type,
                         target_id=target_id, reason=reason, details=details))


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool
    reason: str = Field(min_length=5, max_length=1000)


class AvailabilityChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_accepting_orders: bool
    reason: str = Field(min_length=5, max_length=1000)


class OrderAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str = Field(pattern=r"^(cancelled|disputed|completed)$")
    reason: str = Field(min_length=5, max_length=1000)


class PricingConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    commission_percent: float = Field(ge=0, le=30)
    default_pricing_mode: str = Field(pattern=r"^(mixed|fixed|hourly|project|quote)$")
    dispatch_fee_rial: int = Field(ge=0, le=100_000_000)
    urgent_multiplier: float = Field(ge=1, le=5)


class ContentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(pattern=r"^(banner|page|announcement|faq|campaign)$")
    slug: str = Field(min_length=2, max_length=160, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=2, max_length=180)
    body: str = Field(max_length=20000)
    is_published: bool = False


class ContentUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=2, max_length=180)
    body: str | None = Field(default=None, max_length=20000)
    is_published: bool | None = None


@router.patch("/customers/{customer_id}/status")
def set_customer_status(customer_id: UUID, payload: StatusChange, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    customer = db.get(User, customer_id)
    if customer is None or customer.role != "customer":
        raise HTTPException(status_code=404, detail="Customer not found.")
    if customer.is_active != payload.is_active:
        previous = customer.is_active
        customer.is_active = payload.is_active
        audit(db, admin, "customer.status_changed", "customer", str(customer.id), payload.reason,
              {"from": previous, "to": payload.is_active})
        db.commit()
        db.refresh(customer)
    return {"id": str(customer.id), "is_active": customer.is_active}


@router.patch("/providers/{provider_id}/availability")
def set_provider_availability(provider_id: UUID, payload: AvailabilityChange, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    profile = db.get(ProviderProfile, provider_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Provider not found.")
    if payload.is_accepting_orders and (
        not profile.is_verified or profile.verification_status != "approved"
        or profile.is_suspended or profile.is_terminated
    ):
        raise HTTPException(status_code=409, detail="متخصص تأییدنشده نمی‌تواند سفارش دریافت کند.")
    previous = profile.is_accepting_orders
    profile.is_accepting_orders = payload.is_accepting_orders
    audit(db, admin, "provider.availability_changed", "provider", str(profile.id), payload.reason,
          {"from": previous, "to": payload.is_accepting_orders})
    db.commit()
    return {"id": str(profile.id), "is_accepting_orders": profile.is_accepting_orders}


@router.patch("/orders/{order_id}/status")
def administer_order(order_id: UUID, payload: OrderAction, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found.")
    allowed = {
        "open": {"cancelled", "disputed"},
        "quoted": {"cancelled", "disputed"},
        "accepted": {"cancelled", "disputed"},
        "in_progress": {"disputed", "completed"},
        "disputed": {"cancelled", "completed"},
    }
    if payload.status not in allowed.get(order.status, set()):
        raise HTTPException(status_code=409, detail=f"Transition from {order.status} to {payload.status} is not allowed.")
    previous = order.status
    order.status = payload.status
    audit(db, admin, "order.status_changed", "order", str(order.id), payload.reason,
          {"from": previous, "to": payload.status})
    db.commit()
    db.refresh(order)
    return {"id": str(order.id), "status": order.status}


DEFAULT_PRICING = {
    "commission_percent": 12.0,
    "default_pricing_mode": "mixed",
    "dispatch_fee_rial": 0,
    "urgent_multiplier": 1.0,
}


@router.get("/pricing")
def get_pricing(db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    setting = db.get(PlatformSetting, "pricing")
    return setting.value if setting else DEFAULT_PRICING


@router.put("/pricing")
def update_pricing(payload: PricingConfig, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    value = payload.model_dump()
    setting = db.get(PlatformSetting, "pricing")
    if setting is None:
        setting = PlatformSetting(key="pricing", value=value, updated_by_user_id=admin.id)
        db.add(setting)
    else:
        setting.value = value
        setting.updated_by_user_id = admin.id
        setting.updated_at = datetime.now(timezone.utc)
    audit(db, admin, "pricing.updated", "setting", "pricing", "به‌روزرسانی تعرفه و کمیسیون", value)
    db.commit()
    return value


@router.get("/content")
def list_content(kind: str | None = Query(default=None, pattern=r"^(banner|page|announcement|faq|campaign)$"),
                 db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    query = select(ContentEntry).order_by(ContentEntry.updated_at.desc())
    if kind:
        query = query.where(ContentEntry.kind == kind)
    items = db.scalars(query.limit(500)).all()
    return {"items": [{"id": str(x.id), "kind": x.kind, "slug": x.slug, "title": x.title,
                       "body": x.body, "is_published": x.is_published, "updated_at": x.updated_at} for x in items]}


@router.post("/content", status_code=201)
def create_content(payload: ContentCreate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    entry = ContentEntry(**payload.model_dump())
    db.add(entry)
    audit(db, admin, "content.created", "content", payload.slug, "ایجاد محتوای جدید", {"kind": payload.kind})
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="Content slug already exists.")
    db.refresh(entry)
    return {"id": str(entry.id), "kind": entry.kind, "slug": entry.slug, "title": entry.title,
            "body": entry.body, "is_published": entry.is_published}


@router.patch("/content/{entry_id}")
def update_content(entry_id: UUID, payload: ContentUpdate, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    entry = db.get(ContentEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Content entry not found.")
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(entry, key, value)
    entry.updated_at = datetime.now(timezone.utc)
    audit(db, admin, "content.updated", "content", str(entry.id), "ویرایش محتوای سامانه", changes)
    db.commit()
    return {"id": str(entry.id), "kind": entry.kind, "slug": entry.slug, "title": entry.title,
            "body": entry.body, "is_published": entry.is_published}


@router.get("/audit-logs")
def list_audit_logs(limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db), _admin: User = Depends(require_admin)):
    rows = db.scalars(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(limit)).all()
    return {"items": [{"id": str(x.id), "actor_user_id": str(x.actor_user_id) if x.actor_user_id else None,
                       "action": x.action, "target_type": x.target_type, "target_id": x.target_id,
                       "reason": x.reason, "details": x.details, "created_at": x.created_at} for x in rows]}


@router.delete("/content/{entry_id}", status_code=204)
def delete_content(entry_id: UUID, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    entry = db.get(ContentEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Content entry not found.")
    audit(db, admin, "content.deleted", "content", str(entry.id), "حذف محتوای سامانه",
          {"kind": entry.kind, "slug": entry.slug, "title": entry.title})
    db.delete(entry)
    db.commit()
    return None
