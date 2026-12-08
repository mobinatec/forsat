from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class OtpRequest(BaseModel):
    phone: str = Field(pattern=r"^\+[1-9]\d{7,14}$")


class OtpVerify(BaseModel):
    phone: str = Field(pattern=r"^\+[1-9]\d{7,14}$")
    code: str = Field(pattern=r"^\d{6}$")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class OrderCreate(BaseModel):
    category_id: UUID
    service_id: UUID | None = None
    title: str = Field(min_length=4, max_length=180)
    description: str | None = Field(default=None, max_length=10000)
    scheduled_at: datetime | None = None


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    customer_id: UUID
    category_id: UUID
    service_id: UUID | None
    title: str
    description: str | None
    status: str
    scheduled_at: datetime | None
    agreed_price_rial: int | None
    created_at: datetime


class QuoteCreate(BaseModel):
    price_rial: int = Field(ge=0, le=9_000_000_000_000_000)
    message: str | None = Field(default=None, max_length=5000)
    estimated_duration_hours: int | None = Field(default=None, gt=0, le=87600)
    valid_until: datetime | None = None


class QuoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID
    provider_id: UUID
    price_rial: int
    message: str | None
    estimated_duration_hours: int | None
    status: str
    valid_until: datetime | None
    created_at: datetime
