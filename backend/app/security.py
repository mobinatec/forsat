from uuid import UUID

from fastapi import Header, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User


def get_current_user(
    x_user_id: UUID | None = Header(default=None, alias="X-User-ID"),
    db: Session = __import__("fastapi").Depends(get_db),
) -> User:
    # Temporary identity adapter for integration tests and local development only.
    # Replace with verified OTP/JWT authentication before exposing the API publicly.
    if x_user_id is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication is not configured yet.",
        )
    user = db.get(User, x_user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user.")
    return user
