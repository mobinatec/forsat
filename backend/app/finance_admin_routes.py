from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Integer, String, func, or_, select
from sqlalchemy.orm import Session

from app.core import settings
from app.db import get_db
from app.models import FinanceAdminEvent, Order, PaymentIntent, User, WalletAccount, WalletTransaction
from app.security import get_current_user

router = APIRouter(prefix="/api/v1/admin/finance", tags=["administrator-finance"])


def require_finance_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin" or not current_user.is_active:
        raise HTTPException(status_code=403, detail="دسترسی مدیر مالی مجاز نیست.")
    return current_user


def _wallet_item(wallet: WalletAccount, user: User) -> dict:
    return {
        "wallet_id": str(wallet.id), "user_id": str(user.id), "full_name": user.full_name,
        "phone": user.phone, "role": user.role, "available_balance_rial": wallet.available_balance_rial,
        "held_balance_rial": wallet.held_balance_rial,
        "total_balance_rial": wallet.available_balance_rial + wallet.held_balance_rial,
        "is_frozen": wallet.is_frozen, "frozen_reason": wallet.frozen_reason,
        "created_at": wallet.created_at, "updated_at": wallet.updated_at,
    }


@router.get("/overview")
def finance_overview(db: Session = Depends(get_db), _admin: User = Depends(require_finance_admin)):
    wallet_count, available, held, frozen = db.query(
        func.count(WalletAccount.id), func.coalesce(func.sum(WalletAccount.available_balance_rial), 0),
        func.coalesce(func.sum(WalletAccount.held_balance_rial), 0),
        func.coalesce(func.sum(WalletAccount.is_frozen.cast(Integer)), 0),
    ).one()
    payment_rows = db.query(PaymentIntent.status, func.count(PaymentIntent.id), func.coalesce(func.sum(PaymentIntent.amount_rial), 0)).group_by(PaymentIntent.status).all()
    tx_count = db.scalar(select(func.count(WalletTransaction.id)) ) or 0
    return {
        "currency": "IRR", "sandbox_only": settings.environment.lower() in {"development", "test", "staging", "qa"}, "environment": settings.environment.lower(), "wallet_count": wallet_count,
        "available_balance_rial": int(available), "held_balance_rial": int(held),
        "total_wallet_balance_rial": int(available + held), "frozen_wallet_count": int(frozen),
        "transaction_count": tx_count,
        "payments_by_status": [{"status": status, "count": count, "amount_rial": int(amount)} for status, count, amount in payment_rows],
        "real_gateway_enabled": False,
        "commission_accounting_enabled": False,
    }


@router.get("/wallets")
def finance_wallets(
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db), _admin: User = Depends(require_finance_admin),
):
    query = select(WalletAccount, User).join(User, User.id == WalletAccount.user_id)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(User.full_name.ilike(pattern), User.phone.ilike(pattern), User.id.cast(String).ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(WalletAccount.updated_at.desc()).offset(offset).limit(limit)).all()
    return {"items": [_wallet_item(wallet, user) for wallet, user in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/transactions")
def finance_transactions(
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db), _admin: User = Depends(require_finance_admin),
):
    query = select(WalletTransaction, User).join(User, User.id == WalletTransaction.user_id)
    if q:
        pattern = f"%{q.strip()}%"
        query = query.where(or_(User.full_name.ilike(pattern), User.phone.ilike(pattern), WalletTransaction.description.ilike(pattern), WalletTransaction.reference_id.ilike(pattern), WalletTransaction.idempotency_key.ilike(pattern)))
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(WalletTransaction.created_at.desc()).offset(offset).limit(limit)).all()
    return {"items": [{
        "id": str(tx.id), "user_id": str(user.id), "full_name": user.full_name, "phone": user.phone,
        "type": tx.transaction_type, "amount_rial": tx.amount_rial,
        "available_balance_after_rial": tx.available_balance_after_rial,
        "held_balance_after_rial": tx.held_balance_after_rial, "reference_type": tx.reference_type,
        "reference_id": tx.reference_id, "description": tx.description, "created_at": tx.created_at,
    } for tx, user in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/payments")
def finance_payments(
    payment_status: str | None = Query(default=None, alias="status", pattern=r"^(requires_confirmation|succeeded|failed|settled|refunded)$"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db), _admin: User = Depends(require_finance_admin),
):
    query = select(PaymentIntent, User, Order).join(User, User.id == PaymentIntent.user_id).join(Order, Order.id == PaymentIntent.order_id)
    if payment_status:
        query = query.where(PaymentIntent.status == payment_status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.execute(query.order_by(PaymentIntent.created_at.desc()).offset(offset).limit(limit)).all()
    return {"items": [{
        "id": str(intent.id), "order_id": str(order.id), "order_title": order.title,
        "user_id": str(user.id), "customer_name": user.full_name, "customer_phone": user.phone,
        "amount_rial": intent.amount_rial, "method": intent.payment_method, "status": intent.status,
        "gateway_reference": intent.gateway_reference, "failure_reason": intent.failure_reason,
        "created_at": intent.created_at, "confirmed_at": intent.confirmed_at,
    } for intent, user, order in rows], "total": total, "limit": limit, "offset": offset}


class WalletFreezeUpdate(BaseModel):
    is_frozen: bool
    reason: str = Field(min_length=8, max_length=500)


@router.patch("/wallets/{user_id}/freeze")
def set_wallet_freeze(
    user_id: UUID, payload: WalletFreezeUpdate, db: Session = Depends(get_db),
    admin: User = Depends(require_finance_admin),
):
    if settings.environment.lower() not in {"development", "test", "staging", "qa"}:
        raise HTTPException(status_code=404, detail="عملیات مدیریتی کیف پول فقط در محیط QA و آزمایشی فعال است.")
    wallet = db.scalar(select(WalletAccount).where(WalletAccount.user_id == user_id).with_for_update())
    if wallet is None:
        raise HTTPException(status_code=404, detail="کیف پول این کاربر پیدا نشد.")
    if wallet.is_frozen == payload.is_frozen and (not payload.is_frozen or wallet.frozen_reason == payload.reason.strip()):
        return {"wallet_id": str(wallet.id), "is_frozen": wallet.is_frozen, "replayed": True}
    wallet.is_frozen = payload.is_frozen
    wallet.frozen_reason = payload.reason.strip() if payload.is_frozen else None
    db.add(FinanceAdminEvent(
        admin_user_id=admin.id, wallet_account_id=wallet.id,
        action="freeze" if payload.is_frozen else "unfreeze", reason=payload.reason.strip(),
    ))
    db.commit()
    return {"wallet_id": str(wallet.id), "is_frozen": wallet.is_frozen, "frozen_reason": wallet.frozen_reason, "replayed": False}
