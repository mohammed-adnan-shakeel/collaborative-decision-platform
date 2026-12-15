from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field


class OrganizationCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    slug: str = Field(min_length=3, max_length=100)


class OrganizationUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    status: str
    verified_domain: str | None
    is_verified_org: bool
    plan_tier: str
    my_role: str
    created_at: datetime

    @classmethod
    def from_org(cls, org, my_role: str) -> "OrganizationResponse":
        return cls(
            id=org.id, name=org.name, slug=org.slug, status=org.status,
            verified_domain=org.verified_domain, is_verified_org=org.is_verified_org,
            plan_tier=org.plan_tier, my_role=my_role, created_at=org.created_at,
        )


class OrganizationListResponse(BaseModel):
    organizations: list[OrganizationResponse]


class SettingsResponse(BaseModel):
    allow_reviewer_invites: bool
    allow_owner_edit_others_draft: bool
    allow_reviewer_audit_view: bool
    auto_join_enabled: bool
    auto_join_role: str
    quota_overrides: dict

    @classmethod
    def from_settings(cls, s) -> "SettingsResponse":
        return cls(
            allow_reviewer_invites=s.allow_reviewer_invites,
            allow_owner_edit_others_draft=s.allow_owner_edit_others_draft,
            allow_reviewer_audit_view=s.allow_reviewer_audit_view,
            auto_join_enabled=s.auto_join_enabled,
            auto_join_role=s.auto_join_role,
            quota_overrides=s.quota_overrides or {},
        )


class SettingsUpdateRequest(BaseModel):
    allow_reviewer_invites: bool | None = None
    allow_owner_edit_others_draft: bool | None = None
    allow_reviewer_audit_view: bool | None = None
    auto_join_enabled: bool | None = None
    auto_join_role: str | None = Field(default=None, pattern=r"^(reviewer|member|viewer)$")


class OwnershipTransferInitiateRequest(BaseModel):
    to_user_id: UUID
    new_role_for_me: str = Field(default="reviewer", pattern=r"^(reviewer|member|viewer)$")


class PendingTransferInfo(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_slug: str
    from_user_id: UUID
    from_user_email: str
    from_user_full_name: str
    expires_at: datetime


class PendingTransferListResponse(BaseModel):
    transfers: list[PendingTransferInfo]


class MessageResponse(BaseModel):
    message: str