import hmac
from datetime import datetime, timedelta, timezone
from uuid import UUID

import bcrypt
import jwt
import pyotp
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import settings
from app.db import get_db
from app.models import AdminAccount, AdminLoginAttempt, User
from app.security import create_access_token

router = APIRouter(prefix="/api/v1/admin-auth", tags=["administrator authentication"])


class AdminLoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=12, max_length=128)

    @field_validator("password")
    @classmethod
    def validate_bcrypt_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes.")
        return value


class TempTokenRequest(BaseModel):
    token: str = Field(min_length=20, max_length=4096)


class TotpCodeRequest(TempTokenRequest):
    code: str = Field(pattern=r"^\d{6}$")


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _fernet() -> Fernet:
    key = settings.admin_totp_encryption_key.strip()
    if not key:
        raise HTTPException(status_code=503, detail="کلید رمزنگاری MFA روی سرور تنظیم نشده است.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        raise HTTPException(status_code=503, detail="کلید رمزنگاری MFA معتبر نیست.")


def _temporary_token(user: User, token_type: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "iat": now,
        "exp": now + timedelta(minutes=settings.admin_mfa_token_minutes),
        "type": token_type,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")


def _temporary_account(token: str, expected_type: str, db: Session) -> tuple[User, AdminAccount]:
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"])
        if payload.get("type") != expected_type:
            raise ValueError("Wrong token purpose")
        user_id = UUID(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError):
        raise HTTPException(status_code=401, detail="درخواست MFA منقضی یا نامعتبر است.")
    user = db.get(User, user_id)
    account = db.scalar(select(AdminAccount).where(AdminAccount.user_id == user_id))
    if user is None or not user.is_active or user.role != "admin" or account is None or not account.is_active:
        raise HTTPException(status_code=403, detail="حساب مدیر فعال نیست.")
    return user, account


def _verify_code(account: AdminAccount, code: str, db: Session) -> bool:
    now = datetime.now(timezone.utc)
    throttle = db.scalar(select(AdminLoginAttempt).where(AdminLoginAttempt.email == account.email).with_for_update())
    if throttle and throttle.locked_until and _aware(throttle.locked_until) > now:
        raise HTTPException(status_code=429, detail="تلاش‌های MFA موقتاً مسدود شده‌اند.")
    secret = _secret(account)
    totp = pyotp.TOTP(secret)
    current_step = int(now.timestamp() // totp.interval)
    matched_step = next((step for step in (current_step - 1, current_step, current_step + 1)
                         if hmac.compare_digest(totp.at(step * totp.interval), code)), None)
    valid = matched_step is not None and (
        account.totp_last_used_step is None or matched_step > account.totp_last_used_step
    )
    if throttle is None:
        throttle = AdminLoginAttempt(email=account.email, failed_attempts=0)
        db.add(throttle)
    if not valid:
        throttle.failed_attempts += 1
        throttle.updated_at = now
        if throttle.failed_attempts >= settings.admin_login_max_attempts:
            throttle.locked_until = now + timedelta(minutes=settings.admin_login_lockout_minutes)
            throttle.failed_attempts = 0
        db.commit()
        return False
    throttle.failed_attempts = 0
    throttle.locked_until = None
    throttle.updated_at = now
    account.totp_last_used_step = matched_step
    db.commit()
    return True


def _secret(account: AdminAccount) -> str:
    if not account.totp_secret_encrypted:
        raise HTTPException(status_code=409, detail="ورود دومرحله‌ای هنوز راه‌اندازی نشده است.")
    try:
        return _fernet().decrypt(account.totp_secret_encrypted.encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeDecodeError, ValueError):
        raise HTTPException(status_code=503, detail="بازیابی کلید MFA ممکن نیست؛ تنظیمات رمزنگاری سرور را بررسی کنید.")


@router.post("/login")
def admin_login(payload: AdminLoginRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    email = payload.email.strip().lower()
    throttle = db.scalar(select(AdminLoginAttempt).where(AdminLoginAttempt.email == email).with_for_update())
    if throttle and throttle.locked_until and _aware(throttle.locked_until) > now:
        raise HTTPException(status_code=429, detail="ورود موقتاً مسدود شده است؛ بعداً دوباره تلاش کنید.")

    account = db.scalar(select(AdminAccount).where(AdminAccount.email == email).with_for_update())
    valid = False
    if account is not None and account.is_active:
        try:
            valid = bcrypt.checkpw(payload.password.encode("utf-8"), account.password_hash.encode("utf-8"))
        except (ValueError, TypeError):
            valid = False
    elif account is None and email == settings.admin_login_email.strip().lower() and settings.admin_bootstrap_password:
        valid = hmac.compare_digest(payload.password, settings.admin_bootstrap_password)

    if not valid:
        should_track = account is not None or email == settings.admin_login_email.strip().lower()
        if should_track:
            if throttle is None:
                throttle = AdminLoginAttempt(email=email, failed_attempts=0)
                db.add(throttle)
            throttle.failed_attempts += 1
            throttle.updated_at = now
            if throttle.failed_attempts >= settings.admin_login_max_attempts:
                throttle.locked_until = now + timedelta(minutes=settings.admin_login_lockout_minutes)
                throttle.failed_attempts = 0
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="ایمیل یا رمز عبور نامعتبر است.")

    if account is None:
        user = User(phone=None, role="admin", is_active=True, full_name="مدیر فرصت")
        db.add(user)
        db.flush()
        password_hash = bcrypt.hashpw(payload.password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
        account = AdminAccount(user_id=user.id, email=email, password_hash=password_hash, is_active=True)
        db.add(account)
    else:
        user = db.get(User, account.user_id)
        if user is None or not user.is_active or user.role != "admin":
            db.rollback()
            raise HTTPException(status_code=403, detail="حساب مدیر غیرفعال است.")
    account.last_login_at = now
    if throttle is not None:
        throttle.failed_attempts = 0
        throttle.locked_until = None
        throttle.updated_at = now
    db.commit()

    if not settings.admin_mfa_enabled:
        return {"access_token": create_access_token(user), "expires_in": settings.access_token_minutes * 60}

    if account.totp_enabled:
        return {"mfa_required": True, "challenge_token": _temporary_token(user, "admin_mfa_challenge")}
    return {"mfa_setup_required": True, "setup_token": _temporary_token(user, "admin_mfa_setup")}


@router.post("/mfa/setup")
def setup_totp(payload: TempTokenRequest, db: Session = Depends(get_db)):
    user, account = _temporary_account(payload.token, "admin_mfa_setup", db)
    if account.totp_enabled:
        raise HTTPException(status_code=409, detail="ورود دومرحله‌ای قبلاً فعال شده است.")
    secret = pyotp.random_base32()
    account.totp_secret_encrypted = _fernet().encrypt(secret.encode("ascii")).decode("ascii")
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=account.email, issuer_name="Forsat Admin")
    return {"secret": secret, "provisioning_uri": uri}


@router.post("/mfa/setup/verify")
def verify_totp_setup(payload: TotpCodeRequest, db: Session = Depends(get_db)):
    user, account = _temporary_account(payload.token, "admin_mfa_setup", db)
    if not _verify_code(account, payload.code, db):
        raise HTTPException(status_code=401, detail="کد تأییدکننده معتبر نیست.")
    account.totp_enabled = True
    db.commit()
    return {"access_token": create_access_token(user), "expires_in": settings.access_token_minutes * 60}


@router.post("/mfa/verify")
def verify_totp_login(payload: TotpCodeRequest, db: Session = Depends(get_db)):
    user, account = _temporary_account(payload.token, "admin_mfa_challenge", db)
    if not account.totp_enabled:
        raise HTTPException(status_code=409, detail="ورود دومرحله‌ای برای این حساب فعال نیست.")
    if not _verify_code(account, payload.code, db):
        raise HTTPException(status_code=401, detail="کد تأییدکننده معتبر نیست.")
    return {"access_token": create_access_token(user), "expires_in": settings.access_token_minutes * 60}
