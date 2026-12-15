from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.decision import DecisionInfo

Verdict = Literal["approve", "reject", "request_changes"]


class ReviewCreateRequest(BaseModel):
    decision_version: int = Field(ge=1)
    verdict: Verdict
    comment: str | None = None


class ReviewInfo(BaseModel):
    id: UUID
    decision_id: UUID
    decision_version: int
    reviewer_id: UUID
    verdict: str
    comment: str | None
    created_at: datetime

    @classmethod
    def from_model(cls, r) -> "ReviewInfo":
        return cls(
            id=r.id, decision_id=r.decision_id, decision_version=r.decision_version,
            reviewer_id=r.reviewer_id, verdict=r.verdict, comment=r.comment,
            created_at=r.created_at,
        )


class ReviewSubmitResponse(BaseModel):
    review: ReviewInfo
    decision: DecisionInfo


class ReviewListResponse(BaseModel):
    reviews: list[ReviewInfo]


class ReviewQueueItem(BaseModel):
    decision: DecisionInfo
    my_verdict_on_current_version: str | None = None


class ReviewQueueResponse(BaseModel):
    decisions: list[ReviewQueueItem]
    total: int