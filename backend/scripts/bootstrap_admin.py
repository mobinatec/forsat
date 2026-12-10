import os
import re
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User


def main() -> None:
    phone = os.getenv("FORSAT_ADMIN_PHONE", "").strip()
    if not phone:
        print("FORSAT_ADMIN_PHONE is empty; no administrator account was changed.")
        return
    if not re.fullmatch(r"\+[1-9]\d{7,14}", phone):
        raise SystemExit("FORSAT_ADMIN_PHONE must use E.164 format, for example +989121234567.")

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.phone == phone))
        if user is None:
            user = User(phone=phone, role="admin", is_active=True)
            db.add(user)
        else:
            user.role = "admin"
            user.is_active = True
        db.commit()

    print("Administrator account is provisioned. OTP verification is still required for login.")


if __name__ == "__main__":
    main()
