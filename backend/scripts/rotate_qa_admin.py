"""Rotate the isolated QA administrator password before publishing QA access details."""
import bcrypt
from sqlalchemy import select

from app.core import settings
from app.db import SessionLocal
from app.models import AdminAccount, AdminLoginAttempt, User


def main() -> None:
    email = settings.admin_login_email.strip().lower()
    password = settings.admin_bootstrap_password
    if not password or len(password.encode("utf-8")) > 72:
        raise SystemExit("QA admin bootstrap password is missing or invalid.")

    with SessionLocal() as db:
        account = db.scalar(select(AdminAccount).where(AdminAccount.email == email).with_for_update())
        if account is None:
            print("QA admin will be created on first successful bootstrap login.")
            return

        user = db.get(User, account.user_id)
        if user is None:
            raise SystemExit("QA admin account has no user record.")
        user.role = "admin"
        user.is_active = True
        account.password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")
        account.is_active = True
        account.totp_enabled = False
        account.totp_secret_encrypted = None
        account.totp_last_used_step = None
        attempt = db.scalar(select(AdminLoginAttempt).where(AdminLoginAttempt.email == email).with_for_update())
        if attempt is not None:
            attempt.failed_attempts = 0
            attempt.locked_until = None
        db.commit()
        print("QA administrator password rotated.")


if __name__ == "__main__":
    main()
