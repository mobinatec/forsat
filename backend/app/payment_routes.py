from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core import settings
from app.db import get_db
from app.models import CallSession, LoyaltyAccount, LoyaltyLedgerEntry, Order, PaymentIntent, PromotionCode, PromotionRedemption, ProviderProfile, ProviderViolation, User, WalletAccount, WalletTransaction
from app.security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["wallet-payments-and-calls"])


def sandbox_payments_enabled() -> bool:
    return settings.payments_sandbox_enabled and settings.environment.lower() in {"development", "test", "staging", "qa"}


def _require_sandbox_payments() -> None:
    if not sandbox_payments_enabled():
        raise HTTPException(status_code=404, detail="Sandbox payment tools are not enabled in this environment.")


def _wallet(db: Session, user_id: UUID, *, lock: bool = False) -> WalletAccount:
    query = select(WalletAccount).where(WalletAccount.user_id == user_id)
    if lock:
        query = query.with_for_update()
    wallet = db.scalar(query)
    if wallet is None:
        wallet = WalletAccount(user_id=user_id)
        db.add(wallet)
        db.flush()
    return wallet


def _wallet_json(wallet: WalletAccount) -> dict:
    return {
        "available_balance_rial": wallet.available_balance_rial,
        "held_balance_rial": wallet.held_balance_rial,
        "total_balance_rial": wallet.available_balance_rial + wallet.held_balance_rial,
        "currency": "IRR",
        "sandbox": True, "is_frozen": wallet.is_frozen, "frozen_reason": wallet.frozen_reason,
    }


def _transaction_json(row: WalletTransaction) -> dict:
    return {
        "id": str(row.id), "type": row.transaction_type, "amount_rial": row.amount_rial,
        "available_balance_after_rial": row.available_balance_after_rial,
        "held_balance_after_rial": row.held_balance_after_rial,
        "reference_type": row.reference_type, "reference_id": row.reference_id,
        "description": row.description, "created_at": row.created_at,
    }


def _intent_json(row: PaymentIntent) -> dict:
    return {
        "id": str(row.id), "order_id": str(row.order_id), "amount_rial": row.amount_rial,
        "payment_method": row.payment_method, "status": row.status,
        "gateway": "Forsat Sandbox", "gateway_reference": row.gateway_reference,
        "discount_rial": row.discount_rial, "subtotal_rial": row.amount_rial + row.discount_rial,
        "failure_reason": row.failure_reason, "created_at": row.created_at,
        "confirmed_at": row.confirmed_at,
    }


class SandboxTopUp(BaseModel):
    amount_rial: int = Field(ge=10_000, le=500_000_000)
    idempotency_key: str = Field(min_length=8, max_length=50)


class PaymentIntentCreate(BaseModel):
    order_id: UUID
    payment_method: str = Field(pattern=r"^(sandbox_card|wallet)$")
    coupon_code: str | None = Field(default=None, min_length=3, max_length=40)
    idempotency_key: str = Field(min_length=8, max_length=50)


class SandboxConfirm(BaseModel):
    outcome: str = Field(pattern=r"^(success|failure)$")


class CallCreate(BaseModel):
    order_id: UUID


class CallRespond(BaseModel):
    decision: str = Field(pattern=r"^(accept|reject)$")


class CallSignal(BaseModel):
    kind: str = Field(pattern=r"^(offer|answer|ice)$")
    payload: dict


def _call_json(call: CallSession, current_user: User) -> dict:
    return {
        "id": str(call.id), "order_id": str(call.order_id), "caller_user_id": str(call.caller_user_id),
        "callee_user_id": str(call.callee_user_id), "status": call.status,
        "is_caller": call.caller_user_id == current_user.id,
        "offer_sdp": call.offer_sdp if call.callee_user_id == current_user.id else None,
        "answer_sdp": call.answer_sdp if call.caller_user_id == current_user.id else None,
        "ice_candidates": call.ice_candidates or [],
        "created_at": call.created_at, "answered_at": call.answered_at, "ended_at": call.ended_at,
    }


@router.get("/wallet")
def get_my_wallet(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    wallet = _wallet(db, current_user.id)
    db.commit()
    rows = db.scalars(select(WalletTransaction).where(
        WalletTransaction.user_id == current_user.id
    ).order_by(WalletTransaction.created_at.desc()).limit(50)).all()
    return {**_wallet_json(wallet), "transactions": [_transaction_json(row) for row in rows]}


@router.post("/wallet/sandbox/topups", status_code=status.HTTP_201_CREATED)
def sandbox_wallet_topup(payload: SandboxTopUp, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_sandbox_payments()
    existing = db.scalar(select(WalletTransaction).where(WalletTransaction.idempotency_key == f"topup:{current_user.id}:{payload.idempotency_key}"))
    if existing is not None:
        wallet = _wallet(db, current_user.id)
        return {"wallet": _wallet_json(wallet), "transaction": _transaction_json(existing), "replayed": True}
    wallet = _wallet(db, current_user.id, lock=True)
    if wallet.is_frozen:
        raise HTTPException(status_code=423, detail="کیف پول توسط مدیریت مسدود شده است.")
    wallet.available_balance_rial += payload.amount_rial
    row = WalletTransaction(
        wallet_account_id=wallet.id, user_id=current_user.id, transaction_type="sandbox_topup",
        amount_rial=payload.amount_rial, available_balance_after_rial=wallet.available_balance_rial,
        held_balance_after_rial=wallet.held_balance_rial, reference_type="sandbox_gateway",
        idempotency_key=f"topup:{current_user.id}:{payload.idempotency_key}",
        description="شارژ آزمایشی کیف پول؛ بدون جابه‌جایی پول واقعی",
    )
    db.add(row)
    db.commit()
    db.refresh(wallet)
    db.refresh(row)
    return {"wallet": _wallet_json(wallet), "transaction": _transaction_json(row), "replayed": False}


@router.post("/payments/sandbox/intents", status_code=status.HTTP_201_CREATED)
def create_sandbox_payment_intent(payload: PaymentIntentCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_sandbox_payments()
    order = db.scalar(select(Order).where(Order.id == payload.order_id).with_for_update())
    if order is None:
        raise HTTPException(status_code=404, detail="سفارش پیدا نشد.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="فقط مشتری سفارش می‌تواند پرداخت کند.")
    if order.status != "accepted" or order.agreed_price_rial is None or order.assigned_provider_id is None:
        raise HTTPException(status_code=409, detail="ابتدا پیشنهاد قیمت متخصص را تأیید کنید.")
    key = f"payment:{current_user.id}:{payload.idempotency_key}"
    existing = db.scalar(select(PaymentIntent).where(PaymentIntent.idempotency_key == key))
    if existing is not None:
        if existing.order_id != order.id or existing.payment_method != payload.payment_method:
            raise HTTPException(status_code=409, detail="کلید تکرار برای پرداخت دیگری استفاده شده است.")
        return {**_intent_json(existing), "replayed": True}
    now = datetime.now(timezone.utc)
    completed_or_active = db.scalar(select(PaymentIntent).where(
        PaymentIntent.order_id == order.id,
        or_(
            and_(PaymentIntent.status == "requires_confirmation", PaymentIntent.created_at >= now - timedelta(minutes=15)),
            PaymentIntent.status.in_(["succeeded", "settled"]),
        ),
    ))
    if completed_or_active is not None:
        raise HTTPException(status_code=409, detail="برای این سفارش یک تراکنش فعال یا موفق وجود دارد.")
    promotion = None
    discount = 0
    if payload.coupon_code:
        promotion = db.scalar(select(PromotionCode).where(
            PromotionCode.code == payload.coupon_code.strip().upper()
        ).with_for_update())
        starts = promotion.starts_at if promotion is not None else None
        ends = promotion.ends_at if promotion is not None else None
        if starts is not None and starts.tzinfo is None:
            starts = starts.replace(tzinfo=timezone.utc)
        if ends is not None and ends.tzinfo is None:
            ends = ends.replace(tzinfo=timezone.utc)
        if promotion is None or not promotion.is_active or (promotion.customer_id is not None and promotion.customer_id != current_user.id) or (starts and starts > now) or (ends and ends < now):
            raise HTTPException(status_code=422, detail="کد تخفیف معتبر یا فعال نیست.")
        if order.agreed_price_rial < promotion.min_order_rial:
            raise HTTPException(status_code=422, detail="مبلغ سفارش به حداقل لازم برای این کد تخفیف نمی‌رسد.")
        uses = db.scalar(select(func.count(PromotionRedemption.id)).where(PromotionRedemption.promotion_id == promotion.id)) or 0
        reserved = db.scalar(select(func.count(PaymentIntent.id)).where(
            PaymentIntent.promotion_id == promotion.id,
            PaymentIntent.status == "requires_confirmation", PaymentIntent.created_at >= now - timedelta(minutes=15),
        )) or 0
        customer_uses = db.scalar(select(func.count(PromotionRedemption.id)).where(
            PromotionRedemption.promotion_id == promotion.id, PromotionRedemption.customer_id == current_user.id
        )) or 0
        customer_reserved = db.scalar(select(func.count(PaymentIntent.id)).where(
            PaymentIntent.promotion_id == promotion.id, PaymentIntent.user_id == current_user.id,
            PaymentIntent.status == "requires_confirmation", PaymentIntent.created_at >= now - timedelta(minutes=15),
        )) or 0
        if (promotion.max_uses is not None and uses + reserved >= promotion.max_uses) or customer_uses + customer_reserved >= promotion.per_customer_limit:
            raise HTTPException(status_code=409, detail="سقف استفاده از این کد تخفیف تکمیل شده است.")
        discount = (order.agreed_price_rial * promotion.discount_value // 100
                    if promotion.discount_type == "percent" else promotion.discount_value)
        if promotion.max_discount_rial is not None:
            discount = min(discount, promotion.max_discount_rial)
        discount = min(discount, order.agreed_price_rial - 1)
    intent = PaymentIntent(
        user_id=current_user.id, order_id=order.id, amount_rial=order.agreed_price_rial - discount,
        promotion_id=promotion.id if promotion else None, discount_rial=discount,
        payment_method=payload.payment_method, idempotency_key=key,
    )
    db.add(intent)
    db.commit()
    db.refresh(intent)
    return {**_intent_json(intent), "replayed": False}


@router.post("/payments/sandbox/intents/{intent_id}/confirm")
def confirm_sandbox_payment(intent_id: UUID, payload: SandboxConfirm, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_sandbox_payments()
    intent = db.scalar(select(PaymentIntent).where(PaymentIntent.id == intent_id).with_for_update())
    if intent is None:
        raise HTTPException(status_code=404, detail="تراکنش پیدا نشد.")
    if intent.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="این تراکنش متعلق به شما نیست.")
    if intent.status != "requires_confirmation":
        return {**_intent_json(intent), "replayed": True}
    created_at = intent.created_at
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - created_at > timedelta(minutes=15):
        intent.status = "failed"
        intent.failure_reason = "مهلت پرداخت آزمایشی به پایان رسیده است"
        db.commit()
        db.refresh(intent)
        return {**_intent_json(intent), "replayed": False}
    order = db.scalar(select(Order).where(Order.id == intent.order_id).with_for_update())
    if order is None or order.status != "accepted" or order.agreed_price_rial - intent.discount_rial != intent.amount_rial:
        raise HTTPException(status_code=409, detail="وضعیت یا مبلغ سفارش تغییر کرده است.")
    intent.confirmed_at = datetime.now(timezone.utc)
    if payload.outcome == "failure":
        intent.status = "failed"
        intent.failure_reason = "تراکنش ناموفق آزمایشی"
        db.commit()
        db.refresh(intent)
        return {**_intent_json(intent), "replayed": False}
    wallet = _wallet(db, current_user.id, lock=True)
    if intent.payment_method == "wallet" and wallet.is_frozen:
        raise HTTPException(status_code=423, detail="کیف پول توسط مدیریت مسدود شده است.")
    if intent.payment_method == "wallet" and wallet.available_balance_rial < intent.amount_rial:
        raise HTTPException(status_code=402, detail="موجودی کیف پول کافی نیست.")
    if intent.payment_method == "wallet":
        wallet.available_balance_rial -= intent.amount_rial
    wallet.held_balance_rial += intent.amount_rial
    intent.status = "succeeded"
    intent.gateway_reference = f"FS-SANDBOX-{uuid4().hex[:16].upper()}"
    if intent.promotion_id is not None:
        db.add(PromotionRedemption(
            promotion_id=intent.promotion_id, customer_id=current_user.id,
            order_id=order.id, discount_rial=intent.discount_rial,
        ))
    db.add(WalletTransaction(
        wallet_account_id=wallet.id, user_id=current_user.id, transaction_type="order_hold",
        amount_rial=intent.amount_rial, available_balance_after_rial=wallet.available_balance_rial,
        held_balance_after_rial=wallet.held_balance_rial, reference_type="order", reference_id=str(order.id),
        idempotency_key=f"hold:{intent.id}", description="وجه سفارش در حساب امانی آزمایشی نگهداری شد",
    ))
    db.commit()
    db.refresh(intent)
    return {**_intent_json(intent), "wallet": _wallet_json(wallet), "replayed": False}


@router.get("/orders/{order_id}/payment")
def get_order_payment(order_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="سفارش پیدا نشد.")
    if order.customer_id != current_user.id:
        raise HTTPException(status_code=403, detail="فقط مشتری سفارش می‌تواند وضعیت پرداخت را ببیند.")
    intent = db.scalar(select(PaymentIntent).where(
        PaymentIntent.order_id == order.id, PaymentIntent.user_id == current_user.id
    ).order_by(PaymentIntent.created_at.desc()))
    if intent is None:
        raise HTTPException(status_code=404, detail="برای این سفارش پرداختی ثبت نشده است.")
    return _intent_json(intent)


@router.post("/payments/sandbox/intents/{intent_id}/refund")
def refund_sandbox_payment(intent_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_sandbox_payments()
    intent = db.scalar(select(PaymentIntent).where(PaymentIntent.id == intent_id).with_for_update())
    if intent is None:
        raise HTTPException(status_code=404, detail="تراکنش پیدا نشد.")
    if intent.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="این تراکنش متعلق به شما نیست.")
    if intent.status == "refunded":
        return {**_intent_json(intent), "replayed": True}
    order = db.scalar(select(Order).where(Order.id == intent.order_id).with_for_update())
    if intent.status != "succeeded" or order is None or order.status != "accepted":
        raise HTTPException(status_code=409, detail="فقط پرداخت موفق سفارش پذیرفته‌شده و شروع‌نشده قابل بازپرداخت است.")
    wallet = _wallet(db, current_user.id, lock=True)
    if wallet.held_balance_rial < intent.amount_rial:
        raise HTTPException(status_code=409, detail="مانده امانی برای بازپرداخت کافی نیست.")
    wallet.held_balance_rial -= intent.amount_rial
    wallet.available_balance_rial += intent.amount_rial
    intent.status = "refunded"
    order.status = "cancelled"
    db.add(WalletTransaction(
        wallet_account_id=wallet.id, user_id=current_user.id, transaction_type="order_refund",
        amount_rial=intent.amount_rial, available_balance_after_rial=wallet.available_balance_rial,
        held_balance_after_rial=wallet.held_balance_rial, reference_type="order", reference_id=str(order.id),
        idempotency_key=f"refund:{intent.id}", description="بازپرداخت آزمایشی سفارش",
    ))
    db.commit()
    db.refresh(intent)
    return {**_intent_json(intent), "wallet": _wallet_json(wallet), "replayed": False}


def require_order_paid(db: Session, order: Order) -> None:
    if not (settings.payments_require_checkout and sandbox_payments_enabled()):
        return
    intent = db.scalar(select(PaymentIntent.id).where(PaymentIntent.order_id == order.id, PaymentIntent.status.in_(["succeeded", "settled"])))
    if intent is None:
        raise HTTPException(status_code=402, detail="پیش از شروع خدمت، پرداخت آزمایشی سفارش باید موفق شود.")


def settle_order_payment(db: Session, order: Order) -> None:
    """Release a successful sandbox escrow to the assigned provider exactly once."""
    intent = db.scalar(select(PaymentIntent).where(
        PaymentIntent.order_id == order.id, PaymentIntent.status == "succeeded"
    ).with_for_update())
    if intent is None:
        if settings.payments_require_checkout and sandbox_payments_enabled():
            raise HTTPException(status_code=402, detail="پیش از تکمیل سفارش، پرداخت آزمایشی باید موفق شود.")
        return
    customer_wallet = _wallet(db, intent.user_id, lock=True)
    if customer_wallet.held_balance_rial < intent.amount_rial:
        raise HTTPException(status_code=409, detail="موجودی امانی برای تسویه کافی نیست.")
    provider = db.get(ProviderProfile, order.assigned_provider_id)
    if provider is None:
        raise HTTPException(status_code=409, detail="متخصص تخصیص‌یافته پیدا نشد.")
    provider_wallet = _wallet(db, provider.user_id, lock=True)
    customer_wallet.held_balance_rial -= intent.amount_rial
    pending_penalties = db.scalars(select(ProviderViolation).where(
        ProviderViolation.provider_id == provider.id,
        ProviderViolation.status == "confirmed",
        ProviderViolation.penalty_rial > ProviderViolation.penalty_collected_rial,
    ).order_by(ProviderViolation.created_at.asc()).with_for_update()).all()
    withheld = min(intent.amount_rial, sum(max(0, v.penalty_rial - v.penalty_collected_rial) for v in pending_penalties))
    provider_net = intent.amount_rial - withheld
    provider_wallet.available_balance_rial += provider_net
    transactions = [
        WalletTransaction(
            wallet_account_id=customer_wallet.id, user_id=customer_wallet.user_id, transaction_type="order_release",
            amount_rial=intent.amount_rial, available_balance_after_rial=customer_wallet.available_balance_rial,
            held_balance_after_rial=customer_wallet.held_balance_rial, reference_type="order", reference_id=str(order.id),
            idempotency_key=f"release:{intent.id}", description="آزادسازی وجه امانی سفارش تکمیل‌شده",
        ),
    ]
    if provider_net > 0:
        transactions.append(WalletTransaction(
            wallet_account_id=provider_wallet.id, user_id=provider_wallet.user_id, transaction_type="provider_payout",
            amount_rial=provider_net, available_balance_after_rial=provider_wallet.available_balance_rial,
            held_balance_after_rial=provider_wallet.held_balance_rial, reference_type="order", reference_id=str(order.id),
            idempotency_key=f"payout:{intent.id}", description="واریز سهم خالص متخصص پس از کسر جریمه‌های تأییدشده",
        ))
    remaining = withheld
    for violation in pending_penalties:
        outstanding = max(0, violation.penalty_rial - violation.penalty_collected_rial)
        collected = min(outstanding, remaining)
        if collected <= 0:
            continue
        violation.penalty_collected_rial += collected
        violation.action_taken = "penalty_collected" if violation.penalty_collected_rial >= violation.penalty_rial else "penalty_partial"
        transactions.append(WalletTransaction(
            wallet_account_id=provider_wallet.id, user_id=provider_wallet.user_id, transaction_type="provider_penalty",
            amount_rial=collected, available_balance_after_rial=provider_wallet.available_balance_rial,
            held_balance_after_rial=provider_wallet.held_balance_rial, reference_type="provider_violation", reference_id=str(violation.id),
            idempotency_key=f"penalty:{violation.id}:{order.id}", description="جریمه تأییدشده و مستند؛ کسر از سهم سفارش تکمیل‌شده",
        ))
        remaining -= collected
    db.add_all(transactions)
    points = max(1, intent.amount_rial // 100_000)
    loyalty = db.scalar(select(LoyaltyAccount).where(LoyaltyAccount.customer_id == intent.user_id).with_for_update())
    if loyalty is None:
        loyalty = LoyaltyAccount(customer_id=intent.user_id)
        db.add(loyalty)
        db.flush()
    loyalty.points_balance += points
    loyalty.lifetime_points += points
    loyalty.tier = "platinum" if loyalty.lifetime_points >= 5000 else "gold" if loyalty.lifetime_points >= 1500 else "silver" if loyalty.lifetime_points >= 500 else "bronze"
    db.add(LoyaltyLedgerEntry(account_id=loyalty.id, points_delta=points,
        reason="امتیاز سفارش تکمیل‌شده", reference_type="order", reference_id=str(order.id)))
    intent.status = "settled"


def _require_call_participant(call: CallSession, user: User) -> None:
    if user.id not in {call.caller_user_id, call.callee_user_id}:
        raise HTTPException(status_code=403, detail="شما عضو این تماس نیستید.")


@router.post("/calls", status_code=status.HTTP_201_CREATED)
def create_call(payload: CallCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    order = db.get(Order, payload.order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="سفارش پیدا نشد.")
    if order.status not in {"accepted", "in_progress"} or order.assigned_provider_id is None:
        raise HTTPException(status_code=409, detail="تماس فقط پس از انتخاب متخصص امکان‌پذیر است.")
    provider = db.get(ProviderProfile, order.assigned_provider_id)
    if provider is None:
        raise HTTPException(status_code=409, detail="متخصص سفارش پیدا نشد.")
    if current_user.id == order.customer_id:
        callee_id = provider.user_id
    elif current_user.id == provider.user_id:
        callee_id = order.customer_id
    else:
        raise HTTPException(status_code=403, detail="فقط طرفین سفارش می‌توانند تماس بگیرند.")
    active = db.scalar(select(CallSession).where(
        CallSession.order_id == order.id,
        CallSession.status.in_(["ringing", "accepted"]),
    ).with_for_update())
    active_created_at = active.created_at if active is not None else None
    if active_created_at is not None and active_created_at.tzinfo is None:
        active_created_at = active_created_at.replace(tzinfo=timezone.utc)
    if active is not None and active.status == "ringing" and active_created_at < datetime.now(timezone.utc) - timedelta(seconds=45):
        active.status = "missed"
        active.ended_at = datetime.now(timezone.utc)
        db.flush()
        active = None
    if active is not None:
        raise HTTPException(status_code=409, detail="برای این سفارش تماس فعالی وجود دارد.")
    call = CallSession(order_id=order.id, caller_user_id=current_user.id, callee_user_id=callee_id, status="ringing")
    db.add(call)
    db.commit()
    db.refresh(call)
    return _call_json(call, current_user)


@router.get("/calls/incoming")
def incoming_calls(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    now = datetime.now(timezone.utc)
    stale = db.scalars(select(CallSession).where(
        CallSession.callee_user_id == current_user.id,
        CallSession.status == "ringing",
        CallSession.created_at < now - timedelta(seconds=45),
    )).all()
    for call in stale:
        call.status = "missed"
        call.ended_at = now
    if stale:
        db.commit()
    rows = db.scalars(select(CallSession).where(
        CallSession.callee_user_id == current_user.id, CallSession.status == "ringing"
    ).order_by(CallSession.created_at.desc()).limit(20)).all()
    return {"items": [_call_json(row, current_user) for row in rows]}


@router.get("/calls/{call_id}")
def get_call(call_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    call = db.get(CallSession, call_id)
    if call is None:
        raise HTTPException(status_code=404, detail="تماس پیدا نشد.")
    _require_call_participant(call, current_user)
    return _call_json(call, current_user)


@router.post("/calls/{call_id}/respond")
def respond_to_call(call_id: UUID, payload: CallRespond, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    call = db.scalar(select(CallSession).where(CallSession.id == call_id).with_for_update())
    if call is None:
        raise HTTPException(status_code=404, detail="تماس پیدا نشد.")
    if call.callee_user_id != current_user.id:
        raise HTTPException(status_code=403, detail="فقط دریافت‌کننده می‌تواند تماس را پاسخ دهد.")
    if call.status != "ringing":
        raise HTTPException(status_code=409, detail="این تماس دیگر زنگ نمی‌خورد.")
    call.status = "accepted" if payload.decision == "accept" else "rejected"
    if payload.decision == "accept":
        call.answered_at = datetime.now(timezone.utc)
    else:
        call.ended_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(call)
    return _call_json(call, current_user)


@router.post("/calls/{call_id}/signal")
def send_call_signal(call_id: UUID, payload: CallSignal, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    call = db.scalar(select(CallSession).where(CallSession.id == call_id).with_for_update())
    if call is None:
        raise HTTPException(status_code=404, detail="تماس پیدا نشد.")
    _require_call_participant(call, current_user)
    if call.status != "accepted":
        raise HTTPException(status_code=409, detail="تماس هنوز پذیرفته نشده است.")
    if payload.kind == "offer":
        if current_user.id != call.caller_user_id or call.offer_sdp is not None:
            raise HTTPException(status_code=403, detail="ارسال پیشنهاد تماس مجاز نیست.")
        sdp = payload.payload.get("sdp")
        if not isinstance(sdp, str) or len(sdp) > 100_000:
            raise HTTPException(status_code=422, detail="پیشنهاد WebRTC معتبر نیست.")
        call.offer_sdp = sdp
    elif payload.kind == "answer":
        if current_user.id != call.callee_user_id or call.answer_sdp is not None:
            raise HTTPException(status_code=403, detail="ارسال پاسخ تماس مجاز نیست.")
        sdp = payload.payload.get("sdp")
        if not isinstance(sdp, str) or len(sdp) > 100_000:
            raise HTTPException(status_code=422, detail="پاسخ WebRTC معتبر نیست.")
        call.answer_sdp = sdp
    else:
        if len(call.ice_candidates or []) >= 200:
            raise HTTPException(status_code=429, detail="تعداد پیام‌های ICE از حد مجاز بیشتر است.")
        call.ice_candidates = [*(call.ice_candidates or []), {
            "user_id": str(current_user.id), "candidate": payload.payload,
        }]
    db.commit()
    db.refresh(call)
    return _call_json(call, current_user)


@router.post("/calls/{call_id}/end")
def end_call(call_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    call = db.scalar(select(CallSession).where(CallSession.id == call_id).with_for_update())
    if call is None:
        raise HTTPException(status_code=404, detail="تماس پیدا نشد.")
    _require_call_participant(call, current_user)
    if call.status in {"ringing", "accepted"}:
        call.status = "cancelled" if call.caller_user_id == current_user.id and call.status == "ringing" else "ended"
        call.ended_at = datetime.now(timezone.utc)
        db.commit()
    db.refresh(call)
    return _call_json(call, current_user)
