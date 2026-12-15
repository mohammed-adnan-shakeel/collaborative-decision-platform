from datetime import datetime

from pydantic import BaseModel


class PublicOrgInfo(BaseModel):
    name: str


class PublicAuthorInfo(BaseModel):
    full_name: str


class PublicDecisionInfo(BaseModel):
    public_slug: str
    sequence_num: int
    title: str
    status: str
    impact: str
    context_md: str
    options_md: str
    decision_md: str
    consequences_md: str
    tags: list[str]
    accepted_at: datetime | None
    superseded_at: datetime | None
    superseded_by_public_slug: str | None
    organization: PublicOrgInfo
    author: PublicAuthorInfo

    @classmethod
    def from_parts(cls, decision, org, author, successor, tags) -> "PublicDecisionInfo":
        return cls(
            public_slug=decision.public_slug,
            sequence_num=decision.sequence_num,
            title=decision.title,
            status=decision.status,
            impact=decision.impact,
            context_md=decision.context_md,
            options_md=decision.options_md,
            decision_md=decision.decision_md,
            consequences_md=decision.consequences_md,
            tags=tags,
            accepted_at=decision.accepted_at,
            superseded_at=decision.superseded_at,
            superseded_by_public_slug=successor.public_slug if successor else None,
            organization=PublicOrgInfo(name=org.name),
            author=PublicAuthorInfo(full_name=author.full_name),
        )


class PublishResponse(BaseModel):
    public_slug: str
    is_public: bool