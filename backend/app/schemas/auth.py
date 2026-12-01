"""Pydantic schemas for authentication, users, and user settings."""

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email_or_username: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


class UserUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=120)


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    username: str
    full_name: str | None
    role: str
    is_active: bool
    is_verified: bool
    last_login_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class PasswordResetRequestResponse(BaseModel):
    message: str
    # Returned only in non-production environments when SMTP is unconfigured
    dev_reset_token: str | None = None


class UserSettingsResponse(BaseModel):
    theme: str
    preferred_ai_provider: str
    preferred_model: str | None
    email_notifications: bool
    auto_run_static_analysis: bool
    ai_configured: bool
    github_oauth_configured: bool

    model_config = {"from_attributes": True}


class UserSettingsUpdate(BaseModel):
    theme: str | None = Field(default=None, pattern=r"^(dark|light)$")
    preferred_ai_provider: str | None = Field(default=None, pattern=r"^(gemini|openai)$")
    preferred_model: str | None = Field(default=None, max_length=64)
    email_notifications: bool | None = None
    auto_run_static_analysis: bool | None = None
