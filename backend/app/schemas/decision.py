from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Impact = Literal["low", "medium", "high", "critical"]
Status = Literal["draft", "in_review", "accepted", "rejected", "superseded"]


class DecisionCreateRequest(BaseModel):
    title: str = Field(min_length=1)
    context_md: str = ""
    options_md: str = ""
    decision_md: str = ""
    consequences_md: str = ""
    impact: Impact = "medium"
    tags: list[str] = Field(default_factory=list)
    supersedes_decision_id: UUID | None = None


class DecisionUpdateRequest(BaseModel):
    expected_version: int = Field(ge=0)
    title: str | None = Field(default=None, min_length=1)


class DecisionUpdateRequest(BaseModel):
    expected_version: int = Field(ge=0)
    title: str | None = Field(default=None, min_length=1, max_length=500)
    context_md: str | None = None
    options_md: str | None = None
    decision_md: str | None = None
    consequences_md: str | None = None
    impact: Impact | None = None
    tags: list[str] | None = None


class DecisionInfo(BaseModel):
    id: UUID
    organization_id: UUID
    sequence_num: int
    title: str
    status: Status
    impact: Impact
    context_md: str
    options_md: str
    decision_md: str
    consequences_md: str
    author_id: UUID
    current_version: int
    version_lock: int
    is_public: bool
    public_slug: str | None
    supersedes_decision_id: UUID | None
    superseded_by_id: UUID | None
    rejection_reason: str | None
    tags: list[str]
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    accepted_at: datetime | None
    rejected_at: datetime | None
    superseded_at: datetime | None

    @classmethod
    def from_decision(cls, d, tags: list[str]) -> "DecisionInfo":
        return cls(
            id=d.id, organization_id=d.organization_id, sequence_num=d.sequence_num,
            title=d.title, status=d.status, impact=d.impact,
            context_md=d.context_md, options_md=d.options_md,
            decision_md=d.decision_md, consequences_md=d.consequences_md,
            author_id=d.author_id, current_version=d.current_version,
            version_lock=d.version_lock, is_public=d.is_public,
            public_slug=d.public_slug,
            supersedes_decision_id=d.supersedes_decision_id,
            superseded_by_id=d.superseded_by_id,
            rejection_reason=d.rejection_reason, tags=tags,
            created_at=d.created_at, updated_at=d.updated_at,
            submitted_at=d.submitted_at, accepted_at=d.accepted_at,
            rejected_at=d.rejected_at, superseded_at=d.superseded_at,
        )


class DecisionListResponse(BaseModel):
    decisions: list[DecisionInfo]
    total: int
    limit: int
    offset: int


class DecisionVersionInfo(BaseModel):
    id: UUID
    version_number: int
    content_snapshot: dict
    content_hash: str
    created_by: UUID | None
    change_reason: str
    created_at: datetime

    @classmethod
    def from_version(cls, v) -> "DecisionVersionInfo":
        return cls(
            id=v.id, version_number=v.version_number,
            content_snapshot=v.content_snapshot, content_hash=v.content_hash,
            created_by=v.created_by, change_reason=v.change_reason,
            created_at=v.created_at,
        )


class DecisionVersionListResponse(BaseModel):
    versions: list[DecisionVersionInfo]