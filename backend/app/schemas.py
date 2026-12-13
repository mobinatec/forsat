from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DevLoginRequest(BaseModel):
    phone: str = Field(pattern=r"^\+[1-9]\d{7,14}$")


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
    taxonomy_service_id: UUID | None = None
    service_id: UUID | None = None
    title: str = Field(min_length=4, max_length=180)
    description: str | None = Field(default=None, max_length=10000)
    scheduled_at: datetime | None = None
    request_mode: str = Field(default="marketplace", pattern=r"^(marketplace|immediate|selected|scheduled)$")
    target_provider_id: UUID | None = None
    location_latitude: float | None = Field(default=None, ge=-90, le=90)
    location_longitude: float | None = Field(default=None, ge=-180, le=180)
    location_geo_unit_id: UUID | None = None
    location_address: str | None = Field(default=None, max_length=1000)
    location_postal_code: str | None = Field(default=None, pattern=r"^\d{10}$")


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    customer_id: UUID
    category_id: UUID
    taxonomy_service_id: UUID | None
    service_id: UUID | None
    request_mode: str
    target_provider_id: UUID | None
    assigned_provider_id: UUID | None
    location_latitude: float | None
    location_longitude: float | None
    location_geo_unit_id: UUID | None
    location_address: str | None
    location_postal_code: str | None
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


class ProviderProfileCreate(BaseModel):
    profession_id: UUID | None = None
    headline: str = Field(min_length=3, max_length=180)
    bio: str | None = Field(default=None, max_length=5000)


class ProviderProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    profession_id: UUID | None
    headline: str | None
    bio: str | None
    is_verified: bool
    verification_status: str
    is_accepting_orders: bool
    avatar_url: str | None = None


class ServiceCreate(BaseModel):
    category_id: UUID
    catalog_service_id: UUID | None = None
    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=10000)
    pricing_mode: str = Field(pattern=r"^(fixed|quote|hourly|project)$")
    base_price_rial: int | None = Field(default=None, ge=0, le=9_000_000_000_000_000)


class ServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    provider_id: UUID
    category_id: UUID
    catalog_service_id: UUID | None
    title: str
    description: str | None
    pricing_mode: str
    base_price_rial: int | None
    is_active: bool


class ServiceStatusUpdate(BaseModel):
    is_active: bool


class ProviderAvailabilityUpdate(BaseModel):
    is_accepting_orders: bool


class AdminProviderReviewUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verification_status: str = Field(pattern=r"^(approved|rejected)$")


class ProviderReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(min_length=3, max_length=3000)


class ProviderReviewRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    order_id: UUID
    rating: int
    comment: str
    created_at: datetime



class PortfolioItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    category: str | None = Field(default=None, min_length=2, max_length=80)
