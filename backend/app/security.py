from fastapi import HTTPException, status
from app.models import User


def get_current_user() -> User:
    # Fail closed until OTP/JWT authentication is implemented.
    # Route tests override this dependency; never trust a caller-supplied user ID.
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Authentication is not configured yet.",
    )
