from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import settings
from app.admin_operations import AdminAuditLog
from app.db import get_db
from app.models import (
    LoyaltyAccount, LoyaltyLedgerEntry, PaymentIntent, PromotionCode, PromotionRedemption, ProviderProfile,
    ProviderReward, ProviderViolation, ProviderLiveLocation, User, WalletAccount, WalletTransaction,
)
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["loyalty-promotions-provider-trust"])


def admin_user(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="دسترسی مدیر الزامی است.")
    return user


class PromotionCreate(BaseModel):
    code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    title: str = Field(min_length=2, max_length=160)
    discount_type: str = Field(pattern=r"^(percent|fixed)$")
    discount_value: int = Field(gt=0, le=100_000_000)
    max_discount_rial: int | None = Field(default=None, ge=0)
    min_order_rial: int = Field(default=0, ge=0)
    max_uses: int | None = Field(default=None, gt=0)
    per_customer_limit: int = Field(default=1, ge=1, le=100)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool = True


class LoyaltyAdjustment(BaseModel):
    points_delta: int = Field(ge=-100000, le=100000)
    reason: str = Field(min_length=8, max_length=500)


class ViolationCreate(BaseModel):
    severity: int = Field(ge=1, le=4)
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=10, max_length=5000)
    order_id: UUID | None = None
    evidence_reference: str | None = Field(default=None, max_length=500)
    penalty_rial: int = Field(default=0, ge=0, le=1_000_000_000)


class ViolationDecision(BaseModel):
    decision: str = Field(pattern=r"^(confirmed|dismissed)$")
    reason: str = Field(min_length=8, max_length=1000)


class ScoreUpdate(BaseModel):
    score: float = Field(ge=0, le=100)
    reason: str = Field(min_length=8, max_length=1000)


class RewardCreate(BaseModel):
    amount_rial: int = Field(gt=0, le=1_000_000_000)
    reason: str = Field(min_length=8, max_length=500)


def provider_tier(score: float) -> str:
    if score >= 90:
        return "diamond"
    if score >= 80:
        return "gold"
    if score >= 65:
        return "silver"
    return "standard"


def _promotion_json(x: PromotionCode, uses: int = 0) -> dict:
    return {"id": str(x.id), "code": x.code, "title": x.title, "discount_type": x.discount_type,
        "discount_value": x.discount_value, "max_discount_rial": x.max_discount_rial,
        "min_order_rial": x.min_order_rial, "max_uses": x.max_uses,
        "per_customer_limit": x.per_customer_limit, "starts_at": x.starts_at,
        "ends_at": x.ends_at, "is_active": x.is_active, "used_count": uses}


@router.get("/admin/promotions")
def list_promotions(db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    rows = db.scalars(select(PromotionCode).order_by(PromotionCode.created_at.desc()).limit(500)).all()
    return {"items": [_promotion_json(x, db.scalar(select(func.count()).select_from(PromotionRedemption).where(
        __import__("app.models", fromlist=["PromotionRedemption"]).PromotionRedemption.promotion_id == x.id)) or 0) for x in rows]}


@router.post("/admin/promotions", status_code=201)
def create_promotion(payload: PromotionCreate, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    if payload.discount_type == "percent" and payload.discount_value > 100:
        raise HTTPException(status_code=422, detail="درصد تخفیف نمی‌تواند بیشتر از ۱۰۰ باشد.")
    if payload.ends_at and payload.starts_at and payload.ends_at <= payload.starts_at:
        raise HTTPException(status_code=422, detail="پایان اعتبار باید بعد از شروع باشد.")
    item = PromotionCode(**{**payload.model_dump(), "code": payload.code.upper(), "created_by_user_id": admin.id})
    db.add(item)
    db.add(AdminAuditLog(actor_user_id=admin.id, action="promotion.created", target_type="promotion",
        target_id=payload.code.upper(), reason="ایجاد کد تخفیف", details=payload.model_dump(mode="json")))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="این کد تخفیف قبلاً ثبت شده است.")
    db.refresh(item)
    return _promotion_json(item)


@router.patch("/admin/promotions/{promotion_id}/active")
def set_promotion_active(promotion_id: UUID, is_active: bool, db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    item = db.get(PromotionCode, promotion_id)
    if item is None:
        raise HTTPException(status_code=404, detail="کد تخفیف پیدا نشد.")
    item.is_active = is_active
    db.commit()
    return _promotion_json(item)


@router.get("/promotions/validate")
def validate_promotion(code: str = Query(min_length=3, max_length=40),
                       order_amount_rial: int = Query(gt=0),
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    item = db.scalar(select(PromotionCode).where(PromotionCode.code == code.strip().upper()))
    starts = item.starts_at if item is not None else None
    ends = item.ends_at if item is not None else None
    if starts is not None and starts.tzinfo is None:
        starts = starts.replace(tzinfo=timezone.utc)
    if ends is not None and ends.tzinfo is None:
        ends = ends.replace(tzinfo=timezone.utc)
    if item is None or not item.is_active or (item.customer_id is not None and item.customer_id != user.id) or (starts and starts > now) or (ends and ends < now):
        raise HTTPException(status_code=422, detail="کد تخفیف معتبر یا فعال نیست.")
    if order_amount_rial < item.min_order_rial:
        raise HTTPException(status_code=422, detail="حداقل مبلغ سفارش برای این کد رعایت نشده است.")
    used = db.scalar(select(func.count()).select_from(__import__("app.models", fromlist=["PromotionRedemption"]).PromotionRedemption).where(
        __import__("app.models", fromlist=["PromotionRedemption"]).PromotionRedemption.promotion_id == item.id)) or 0
    mine = db.scalar(select(func.count()).select_from(__import__("app.models", fromlist=["PromotionRedemption"]).PromotionRedemption).where(
        __import__("app.models", fromlist=["PromotionRedemption"]).PromotionRedemption.promotion_id == item.id,
        __import__("app.models", fromlist=["PromotionRedemption"]).PromotionRedemption.customer_id == user.id)) or 0
    if (item.max_uses is not None and used >= item.max_uses) or mine >= item.per_customer_limit:
        raise HTTPException(status_code=409, detail="سقف استفاده از کد تخفیف تکمیل شده است.")
    discount = order_amount_rial * item.discount_value // 100 if item.discount_type == "percent" else item.discount_value
    if item.max_discount_rial is not None:
        discount = min(discount, item.max_discount_rial)
    return {"code": item.code, "discount_rial": min(discount, order_amount_rial - 1),
        "payable_rial": order_amount_rial - min(discount, order_amount_rial - 1)}


@router.get("/loyalty/me")
def my_loyalty(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    account = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.customer_id == user.id))
    if account is None:
        return {"points_balance": 0, "lifetime_points": 0, "tier": "bronze", "ledger": []}
    entries = db.scalars(select(LoyaltyLedgerEntry).where(LoyaltyLedgerEntry.account_id == account.id)
        .order_by(LoyaltyLedgerEntry.created_at.desc()).limit(50)).all()
    return {"points_balance": account.points_balance, "lifetime_points": account.lifetime_points,
        "tier": account.tier, "ledger": [{"points_delta": x.points_delta, "reason": x.reason,
        "created_at": x.created_at} for x in entries]}


@router.get("/admin/loyalty")
def list_loyalty_accounts(q: str | None = None, db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    query = select(LoyaltyAccount, User).join(User, User.id == LoyaltyAccount.customer_id)
    if q:
        query = query.where((User.full_name.ilike(f"%{q}%")) | (User.phone.ilike(f"%{q}%")))
    rows = db.execute(query.order_by(LoyaltyAccount.points_balance.desc()).limit(300)).all()
    return {"items": [{"customer_id": str(a.customer_id), "name": u.full_name, "phone": u.phone,
        "points_balance": a.points_balance, "lifetime_points": a.lifetime_points, "tier": a.tier} for a,u in rows]}


@router.post("/admin/loyalty/{customer_id}/adjust")
def adjust_loyalty(customer_id: UUID, payload: LoyaltyAdjustment, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    account = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.customer_id == customer_id).with_for_update())
    if account is None:
        customer = db.get(User, customer_id)
        if customer is None or customer.role != "customer":
            raise HTTPException(status_code=404, detail="مشتری پیدا نشد.")
        account = LoyaltyAccount(customer_id=customer_id)
        db.add(account)
        db.flush()
    if account.points_balance + payload.points_delta < 0:
        raise HTTPException(status_code=409, detail="امتیاز قابل کسر کافی نیست.")
    account.points_balance += payload.points_delta
    db.add(AdminAuditLog(actor_user_id=admin.id, action="loyalty.adjusted", target_type="customer",
        target_id=str(customer_id), reason=payload.reason, details={"points_delta": payload.points_delta}))
    if payload.points_delta > 0:
        account.lifetime_points += payload.points_delta
    account.tier = "platinum" if account.lifetime_points >= 5000 else "gold" if account.lifetime_points >= 1500 else "silver" if account.lifetime_points >= 500 else "bronze"
    db.add(LoyaltyLedgerEntry(account_id=account.id, points_delta=payload.points_delta,
        reason=payload.reason, created_by_user_id=admin.id))
    db.commit()
    return {"points_balance": account.points_balance, "lifetime_points": account.lifetime_points, "tier": account.tier}


@router.get("/admin/providers/reputation")
def provider_reputation(db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    rows = db.execute(select(ProviderProfile, User).join(User, User.id == ProviderProfile.user_id)
        .order_by(ProviderProfile.performance_score.desc()).limit(500)).all()
    items = []
    now = datetime.now(timezone.utc)
    for p, u in rows:
        live = db.get(ProviderLiveLocation, p.id)
        expiry = live.expires_at if live is not None else None
        if expiry is not None and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        online = bool(p.is_accepting_orders and live is not None and live.consented and expiry is not None and expiry > now)
        items.append({"id": str(p.id), "name": u.full_name, "phone": u.phone,
        "score": p.performance_score, "tier": p.provider_tier, "disciplinary_status": p.disciplinary_status,
        "is_suspended": p.is_suspended, "is_terminated": p.is_terminated,
        "is_online": online, "is_accepting_orders": p.is_accepting_orders, "violation_count": db.scalar(select(func.count(ProviderViolation.id)).where(
            ProviderViolation.provider_id == p.id, ProviderViolation.status == "confirmed")) or 0})
    return {"items": items}


@router.patch("/admin/providers/{provider_id}/score")
def update_provider_score(provider_id: UUID, payload: ScoreUpdate, db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    provider = db.get(ProviderProfile, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="متخصص پیدا نشد.")
    previous_score = provider.performance_score
    provider.performance_score = payload.score
    provider.provider_tier = provider_tier(payload.score)
    db.add(AdminAuditLog(actor_user_id=_admin.id, action="provider.score_updated", target_type="provider",
        target_id=str(provider.id), reason=payload.reason, details={"from": previous_score, "to": payload.score, "tier": provider.provider_tier}))
    db.commit()
    return {"score": provider.performance_score, "tier": provider.provider_tier, "reason": payload.reason}


@router.post("/admin/providers/{provider_id}/violations", status_code=201)
def create_violation(provider_id: UUID, payload: ViolationCreate, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    provider = db.get(ProviderProfile, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="متخصص پیدا نشد.")
    item = ProviderViolation(provider_id=provider.id, severity=payload.severity, category=payload.category,
        description=payload.description, order_id=payload.order_id, evidence_reference=payload.evidence_reference,
        penalty_rial=payload.penalty_rial, status="under_review", action_taken="review")
    db.add(item)
    db.add(AdminAuditLog(actor_user_id=admin.id, action="provider.violation_reported", target_type="provider",
        target_id=str(provider.id), reason=payload.description, details={"violation_id": str(item.id), "severity": payload.severity, "category": payload.category, "penalty_rial": payload.penalty_rial}))
    db.commit()
    db.refresh(item)
    return {"id": str(item.id), "status": item.status, "action_taken": item.action_taken,
        "message": "تخلف برای بررسی ثبت شد؛ تا زمان تأیید، جریمه یا تعلیق اعمال نمی‌شود."}


@router.patch("/admin/providers/violations/{violation_id}/decision")
def decide_violation(violation_id: UUID, payload: ViolationDecision, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    item = db.scalar(select(ProviderViolation).where(ProviderViolation.id == violation_id).with_for_update())
    if item is None:
        raise HTTPException(status_code=404, detail="گزارش تخلف پیدا نشد.")
    if item.status not in {"under_review", "appealed"}:
        raise HTTPException(status_code=409, detail="این پرونده قبلاً تعیین تکلیف شده است.")
    provider = db.scalar(select(ProviderProfile).where(ProviderProfile.id == item.provider_id).with_for_update())
    item.status = payload.decision
    item.reviewed_by_user_id = admin.id
    item.reviewed_at = datetime.now(timezone.utc)
    if payload.decision == "dismissed":
        item.action_taken = "dismissed"
        remaining_cases = db.scalars(select(ProviderViolation).where(
            ProviderViolation.provider_id == provider.id,
            ProviderViolation.status == "confirmed",
        )).all()
        confirmed_count = len(remaining_cases)
        if any(v.severity >= 4 for v in remaining_cases) or confirmed_count >= 5:
            provider.is_terminated = True
            provider.is_suspended = True
            provider.is_accepting_orders = False
            provider.disciplinary_status = "terminated"
        elif any(v.severity >= 3 for v in remaining_cases) or confirmed_count >= 3:
            provider.is_terminated = False
            provider.is_suspended = True
            provider.is_accepting_orders = False
            provider.disciplinary_status = "suspended"
        else:
            provider.is_terminated = False
            provider.is_suspended = False
            provider.disciplinary_status = "penalty" if any(v.penalty_rial > v.penalty_collected_rial for v in remaining_cases) else "warning" if confirmed_count else "good"
    else:
        confirmed = db.scalar(select(func.count(ProviderViolation.id)).where(
            ProviderViolation.provider_id == provider.id,
            ProviderViolation.status == "confirmed",
        )) or 0
        # Include the current case, which is not yet committed as confirmed.
        count = confirmed
        if item.severity >= 4 or count >= 5:
            provider.is_terminated = True
            provider.is_suspended = True
            provider.is_accepting_orders = False
            provider.disciplinary_status = "terminated"
            item.action_taken = "termination"
        elif item.severity >= 3 or count >= 3:
            provider.is_suspended = True
            provider.is_accepting_orders = False
            provider.disciplinary_status = "suspended"
            item.action_taken = "suspension"
        elif item.penalty_rial > 0 or item.severity == 2 or count >= 2:
            provider.disciplinary_status = "penalty"
            item.action_taken = "penalty_pending" if item.penalty_rial > 0 else "warning"
        else:
            provider.disciplinary_status = "warning"
            item.action_taken = "warning"
    db.add(AdminAuditLog(actor_user_id=admin.id, action="provider.violation_decided", target_type="provider_violation",
        target_id=str(item.id), reason=payload.reason, details={"decision": payload.decision, "action_taken": item.action_taken, "severity": item.severity}))
    db.commit()
    return {"status": item.status, "action_taken": item.action_taken,
        "provider_status": provider.disciplinary_status, "is_suspended": provider.is_suspended,
        "is_terminated": provider.is_terminated}


@router.post("/admin/providers/{provider_id}/rewards", status_code=201)
def create_provider_reward(provider_id: UUID, payload: RewardCreate, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    provider = db.get(ProviderProfile, provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="متخصص پیدا نشد.")
    reward = ProviderReward(provider_id=provider.id, amount_rial=payload.amount_rial,
        reason=payload.reason, created_by_user_id=admin.id, status="pending")
    db.add(reward)
    db.commit()
    db.refresh(reward)
    return {"id": str(reward.id), "amount_rial": reward.amount_rial, "status": reward.status,
        "message": "پاداش ثبت شد و تا زمان تسویهٔ مالی، به کیف پول واریز نشده است."}


@router.get("/admin/providers/violations")
def list_provider_violations(
    status_filter: str = Query(default="under_review", pattern=r"^(under_review|confirmed|dismissed|appealed|all)$"),
    db: Session = Depends(get_db),
    _admin: User = Depends(admin_user),
):
    query = select(ProviderViolation, ProviderProfile, User).join(
        ProviderProfile, ProviderProfile.id == ProviderViolation.provider_id
    ).join(User, User.id == ProviderProfile.user_id)
    if status_filter != "all":
        query = query.where(ProviderViolation.status == status_filter)
    rows = db.execute(query.order_by(ProviderViolation.created_at.desc()).limit(500)).all()
    return {"items": [{"id": str(v.id), "provider_id": str(p.id), "provider_name": u.full_name,
        "provider_phone": u.phone, "severity": v.severity, "category": v.category,
        "description": v.description, "evidence_reference": v.evidence_reference,
        "status": v.status, "penalty_rial": v.penalty_rial, "action_taken": v.action_taken,
        "created_at": v.created_at} for v,p,u in rows]}


@router.get("/admin/providers/rewards")
def list_provider_rewards(db: Session = Depends(get_db), _admin: User = Depends(admin_user)):
    rows = db.execute(select(ProviderReward, ProviderProfile, User)
        .join(ProviderProfile, ProviderProfile.id == ProviderReward.provider_id)
        .join(User, User.id == ProviderProfile.user_id)
        .order_by(ProviderReward.created_at.desc()).limit(500)).all()
    return {"items": [{"id": str(r.id), "provider_id": str(p.id), "provider_name": u.full_name,
        "amount_rial": r.amount_rial, "reason": r.reason, "status": r.status,
        "created_at": r.created_at} for r,p,u in rows]}


@router.post("/admin/providers/rewards/{reward_id}/credit-wallet")
def credit_provider_reward_wallet(reward_id: UUID, db: Session = Depends(get_db), admin: User = Depends(admin_user)):
    if settings.environment.lower() not in {"development", "test", "staging", "qa"}:
        raise HTTPException(status_code=404, detail="اعتبار پاداش فقط در کیف پول آزمایشی قابل ثبت است؛ تسویه بانکی فعال نیست.")
    reward = db.scalar(select(ProviderReward).where(ProviderReward.id == reward_id).with_for_update())
    if reward is None:
        raise HTTPException(status_code=404, detail="پاداش پیدا نشد.")
    if reward.status == "paid":
        return {"id": str(reward.id), "status": "paid", "replayed": True}
    provider = db.get(ProviderProfile, reward.provider_id)
    if provider is None:
        raise HTTPException(status_code=404, detail="متخصص پیدا نشد.")
    wallet = db.scalar(select(WalletAccount).where(WalletAccount.user_id == provider.user_id).with_for_update())
    if wallet is None:
        wallet = WalletAccount(user_id=provider.user_id)
        db.add(wallet)
        db.flush()
    if wallet.is_frozen:
        raise HTTPException(status_code=423, detail="کیف پول متخصص مسدود است؛ ابتدا پرونده کیف پول را بررسی کنید.")
    wallet.available_balance_rial += reward.amount_rial
    db.add(WalletTransaction(
        wallet_account_id=wallet.id, user_id=provider.user_id, transaction_type="provider_reward",
        amount_rial=reward.amount_rial, available_balance_after_rial=wallet.available_balance_rial,
        held_balance_after_rial=wallet.held_balance_rial, reference_type="provider_reward",
        reference_id=str(reward.id), idempotency_key=f"provider-reward:{reward.id}",
        description="اعتبار پاداش عملکرد متخصص در کیف پول آزمایشی",
    ))
    reward.status = "paid"
    db.commit()
    return {"id": str(reward.id), "status": reward.status, "credited_amount_rial": reward.amount_rial,
        "message": "اعتبار پاداش در کیف پول آزمایشی ثبت شد؛ پرداخت بانکی واقعی انجام نشده است."}


@router.post("/loyalty/redeem")
def redeem_loyalty_points(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role != "customer":
        raise HTTPException(status_code=403, detail="تبدیل امتیاز باشگاه فقط برای حساب مشتری فعال است.")
    account = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.customer_id == user.id).with_for_update())
    if account is None or account.points_balance < 500:
        raise HTTPException(status_code=409, detail="برای دریافت کد تخفیف، حداقل ۵۰۰ امتیاز لازم است.")
    now = datetime.now(timezone.utc)
    code = "LOYALTY-" + uuid4().hex[:10].upper()
    promotion = PromotionCode(
        code=code, customer_id=user.id, title="جایزه تبدیل ۵۰۰ امتیاز باشگاه",
        discount_type="fixed", discount_value=500_000, min_order_rial=1,
        max_uses=1, per_customer_limit=1, starts_at=now,
        ends_at=now + timedelta(days=30), is_active=True,
    )
    account.points_balance -= 500
    db.add(promotion)
    db.flush()
    db.add(LoyaltyLedgerEntry(account_id=account.id, points_delta=-500,
        reason="تبدیل ۵۰۰ امتیاز به کد تخفیف ۵۰ هزار تومانی",
        reference_type="promotion", reference_id=code))
    db.commit()
    return {"code": code, "discount_rial": 500_000, "discount_toman": 50_000,
        "points_spent": 500, "points_balance": account.points_balance,
        "expires_at": promotion.ends_at}
