from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DomainChallengeRequest(BaseModel):
    domain: str = Field(min_length=3, max_length=255)


class DomainChallengeResponse(BaseModel):
    id: UUID
    domain: str
    record_type: str = "TXT"
    record_name: str
    record_value: str
    expires_at: datetime


class DomainVerificationInfo(BaseModel):
    id: UUID
    domain: str
    status: str
    expires_at: datetime
    verified_at: datetime | None


class DomainListResponse(BaseModel):
    domains: list[DomainVerificationInfo]


class AutoJoinScanResponse(BaseModel):
    joined_organization_ids: list[UUID]