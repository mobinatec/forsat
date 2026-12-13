import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import settings
from app.db import get_db
from app.models import OtpChallenge, User
from app.schemas import DevLoginRequest, OtpRequest, OtpVerify, TokenResponse
from app.security import create_access_token, hash_otp
from app.sms import SmsDeliveryError, send_otp

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])

def _dev_login_is_enabled() -> bool:
    # Never permit passwordless authentication in a production environment.
    return settings.dev_auth_enabled and settings.environment.lower() in {"development", "test", "staging"}


@router.get("/mode")
def authentication_mode():
    return {"dev_login_enabled": _dev_login_is_enabled(), "otp_enabled": True, "provider_documents_optional": settings.environment.lower() == "staging"}


@router.post("/dev-login", response_model=TokenResponse)
def development_login(payload: DevLoginRequest, db: Session = Depends(get_db)):
    """Passwordless test login, explicitly disabled in production."""
    if not _dev_login_is_enabled():
        raise HTTPException(status_code=404, detail="Not found.")
    user = db.scalar(select(User).where(User.phone == payload.phone))
    if user is not None and user.role == "admin":
        raise HTTPException(status_code=403, detail="حساب مدیر از مسیر ورود آزمایشی قابل استفاده نیست.")
    if user is None:
        user = User(phone=payload.phone)
        db.add(user)
        db.flush()
    if not user.is_active:
        raise HTTPException(status_code=403, detail="حساب کاربری غیرفعال است.")
    token = create_access_token(user)
    db.commit()
    return TokenResponse(access_token=token, expires_in=settings.access_token_minutes * 60)




@router.post("/otp/request")
def request_otp(payload: OtpRequest, db: Session = Depends(get_db)):
    existing_user = db.scalar(select(User).where(User.phone == payload.phone))
    if existing_user is not None and existing_user.role == "admin":
        raise HTTPException(status_code=403, detail="این حساب از مسیر ورود کاربران قابل استفاده نیست. لطفاً از روش ورود مخصوص حساب خود استفاده کنید.")
    now = datetime.now(timezone.utc)
    is_development = settings.environment.lower() in {"development", "test"}
    debug_delivery = (
        is_development
        and settings.otp_debug_response
        and not settings.kavenegar_api_key
    )
    if not debug_delivery and (
        not settings.kavenegar_api_key or not settings.kavenegar_otp_template
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ارسال کد ورود در حال حاضر فعال نیست؛ تنظیمات پیامک سامانه کامل نشده است. لطفاً بعداً دوباره تلاش کنید یا با پشتیبانی تماس بگیرید.",
        )

    count = db.scalar(
        select(func.count(OtpChallenge.id)).where(
            OtpChallenge.phone == payload.phone,
            OtpChallenge.created_at >= now - timedelta(seconds=settings.otp_window_seconds),
        )
    ) or 0
    if count >= settings.otp_max_requests:
        raise HTTPException(status_code=429, detail="درخواست دریافت کد بیش از حد مجاز است. لطفاً چند دقیقه صبر کنید و دوباره تلاش کنید.")

    code = f"{secrets.randbelow(1_000_000):06d}"
    for previous in db.scalars(
        select(OtpChallenge).where(
            OtpChallenge.phone == payload.phone,
            OtpChallenge.consumed_at.is_(None),
        )
    ).all():
        previous.consumed_at = now

    challenge = OtpChallenge(
        phone=payload.phone,
        code_hash=hash_otp(payload.phone, code),
        expires_at=now + timedelta(seconds=settings.otp_ttl_seconds),
    )
    db.add(challenge)
    db.commit()

    if not debug_delivery:
        try:
            send_otp(payload.phone, code)
        except SmsDeliveryError:
            challenge.consumed_at = datetime.now(timezone.utc)
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="ارسال پیامک انجام نشد. کمی بعد دوباره تلاش کنید.",
            )

    response = {"message": "کد تأیید ارسال شد.", "expires_in": settings.otp_ttl_seconds}
    if debug_delivery:
        response["debug_code"] = code
    return response


@router.post("/otp/verify", response_model=TokenResponse)
def verify_otp(payload: OtpVerify, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    challenge = db.scalar(
        select(OtpChallenge)
        .where(
            OtpChallenge.phone == payload.phone,
            OtpChallenge.consumed_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .with_for_update()
    )
    if challenge is None:
        raise HTTPException(status_code=400, detail="کد تأیید نامعتبر یا منقضی شده است.")
    expires_at = challenge.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=400, detail="کد تأیید نامعتبر یا منقضی شده است.")
    if challenge.attempts >= settings.otp_max_attempts:
        raise HTTPException(status_code=429, detail="تعداد دفعات واردکردن کد بیش از حد مجاز است. لطفاً کمی بعد دوباره تلاش کنید.")
    if not secrets.compare_digest(challenge.code_hash, hash_otp(payload.phone, payload.code)):
        challenge.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="کد تأیید نامعتبر است.")

    challenge.consumed_at = now
    user = db.scalar(select(User).where(User.phone == payload.phone))
    if user is None:
        user = User(phone=payload.phone)
        db.add(user)
        db.flush()
    if user.role == "admin":
        db.commit()
        raise HTTPException(status_code=403, detail="این حساب از مسیر ورود کاربران قابل استفاده نیست. لطفاً از روش ورود مخصوص حساب خود استفاده کنید.")
    if not user.is_active:
        db.commit()
        raise HTTPException(status_code=403, detail="حساب کاربری شما غیرفعال است. برای پیگیری با پشتیبانی تماس بگیرید.")
    token = create_access_token(user)
    db.commit()
    return TokenResponse(
        access_token=token,
        expires_in=settings.access_token_minutes * 60,
    )
