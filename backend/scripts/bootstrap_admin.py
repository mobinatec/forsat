"""Promote an existing OTP-verified user to administrator from a trusted shell.

Run from backend with FORSAT_ADMIN_PHONE set:
    FORSAT_ADMIN_PHONE=+989120000000 PYTHONPATH=. python scripts/bootstrap_admin.py
"""
import os

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User


def main() -> None:
    phone = os.environ.get("FORSAT_ADMIN_PHONE", "").strip()
    if not phone.startswith("+") or len(phone) < 9:
        raise SystemExit("Set FORSAT_ADMIN_PHONE to the existing user's E.164 phone number.")

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.phone == phone))
        if user is None:
            raise SystemExit("User not found. The user must sign in once before promotion.")
        user.role = "admin"
        db.commit()
        print("Administrator role assigned.")


if __name__ == "__main__":
    main()
