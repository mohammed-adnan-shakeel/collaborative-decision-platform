from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=8, max_length=200)
    turnstile_token: str | None = None


class RegisterResponse(BaseModel):
    message: str
    test_otp: str | None = None


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    otp: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    turnstile_token: str | None = None


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str


class MessageResponse(BaseModel):
    message: str


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=200)


class UserResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    is_email_verified: bool
    status: str
    created_at: datetime

    @classmethod
    def from_user(cls, user) -> "UserResponse":
        return cls(
            id=user.id, email=user.email, full_name=user.full_name,
            is_email_verified=user.is_email_verified, status=user.status,
            created_at=user.created_at,
        )


class SessionInfo(BaseModel):
    id: UUID
    user_agent: str | None
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    is_current: bool

    @classmethod
    def from_model(cls, s, is_current: bool = False) -> "SessionInfo":
        return cls(
            id=s.id, user_agent=s.user_agent, created_at=s.created_at,
            last_used_at=s.last_used_at, expires_at=s.expires_at, is_current=is_current,
        )


class SessionListResponse(BaseModel):
    sessions: list[SessionInfo]


class AuthMethodInfo(BaseModel):
    provider: str  # 'password' or 'google'
    created_at: datetime | None = None


class AuthMethodListResponse(BaseModel):
    methods: list[AuthMethodInfo]