from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class InvitationCreateRequest(BaseModel):
    email: EmailStr
    role: str = Field(pattern=r"^(reviewer|member|viewer)$")
    max_uses: int = Field(default=1, ge=1, le=100)
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class InvitationInfo(BaseModel):
    id: UUID
    email: str
    role: str
    expires_at: datetime
    max_uses: int
    used_count: int
    revoked_at: datetime | None
    created_at: datetime

    @classmethod
    def from_model(cls, inv) -> "InvitationInfo":
        return cls(
            id=inv.id, email=inv.email, role=inv.role, expires_at=inv.expires_at,
            max_uses=inv.max_uses, used_count=inv.used_count,
            revoked_at=inv.revoked_at, created_at=inv.created_at,
        )


class InvitationListResponse(BaseModel):
    invitations: list[InvitationInfo]


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=10)


class InvitationPreviewResponse(BaseModel):
    organization_name: str
    organization_slug: str
    role: str
    expires_at: datetime


class InvitationAcceptedResponse(BaseModel):
    organization_id: UUID
    role: str