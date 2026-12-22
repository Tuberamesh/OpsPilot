from datetime import datetime
from typing import Literal
import re
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.user import UserRole

def normalize_email(value: object) -> object:
    if not isinstance(value, str):
        return value
    email = value.strip().casefold()
    if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is None:
        raise ValueError("A valid email address is required.")
    return email


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=256)

    _normalize_email = field_validator("email", mode="before")(normalize_email)


class RegisterRequest(Credentials):
    pass


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    _normalize_email = field_validator("email", mode="before")(normalize_email)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserResponse


class AdminUserCreate(Credentials):
    role: UserRole


class AdminUserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: UserRole | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def require_change(self) -> "AdminUserUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one account field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Account fields cannot be null.")
        return self


class AuditEventResponse(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    resource_type: str
    resource_id: str
    outcome: Literal["success", "failure", "denied", "rejected", "error"]
    details: dict[str, object]
    created_at: datetime


class PaginatedAuditEvents(BaseModel):
    items: list[AuditEventResponse]
    total: int
    page: int
    page_size: int
    pages: int
