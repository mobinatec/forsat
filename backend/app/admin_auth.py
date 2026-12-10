import hmac
from datetime import datetime, timedelta, timezone

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import settings
from app.db import get_db
from app.models import AdminAccount, AdminLoginAttempt, User
from app.security import create_access_token
from app.schemas import TokenResponse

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


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


@router.post("/login", response_model=TokenResponse)
def admin_login(payload: AdminLoginRequest, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    email = payload.email.strip().lower()
    throttle = db.scalar(select(AdminLoginAttempt).where(AdminLoginAttempt.email == email).with_for_update())
    if throttle and throttle.locked_until and _aware(throttle.locked_until) > now:
        raise HTTPException(status_code=429, detail="ورود موقتاً مسدود شده است؛ بعداً دوباره تلاش کنید.")

    account = db.scalar(select(AdminAccount).where(AdminAccount.email == email).with_for_update())
    print("ADMIN_AUTH_DIAGNOSTIC", email, account is not None, account.is_active if account is not None else None)
    valid = False
    if account is not None and account.is_active:
        try:
            valid = bcrypt.checkpw(payload.password.encode("utf-8"), account.password_hash.encode("utf-8"))
        except (ValueError, TypeError):
            valid = False
    elif account is None and email == settings.admin_login_email.strip().lower() and settings.admin_bootstrap_password:
        # First administrator is provisioned only when an operator supplies the password via server secrets.
        valid = hmac.compare_digest(payload.password, settings.admin_bootstrap_password)

    print("ADMIN_AUTH_PASSWORD_VALID", valid)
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
    token = create_access_token(user)
    db.commit()
    return TokenResponse(access_token=token, expires_in=settings.access_token_minutes * 60)
