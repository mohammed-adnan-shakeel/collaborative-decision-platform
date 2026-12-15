from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class CommentCreateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    parent_comment_id: UUID | None = None


class CommentUpdateRequest(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class CommentAuthorInfo(BaseModel):
    id: UUID
    full_name: str


class CommentInfo(BaseModel):
    id: UUID
    decision_id: UUID
    parent_comment_id: UUID | None
    author: CommentAuthorInfo
    body: str | None  # null for deleted comments
    is_deleted: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None

    @classmethod
    def from_model(cls, comment, user) -> "CommentInfo":
        return cls(
            id=comment.id,
            decision_id=comment.decision_id,
            parent_comment_id=comment.parent_comment_id,
            author=CommentAuthorInfo(id=user.id, full_name=user.full_name),
            body=None if comment.deleted_at else comment.body,
            is_deleted=comment.deleted_at is not None,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
            deleted_at=comment.deleted_at,
        )


class CommentListResponse(BaseModel):
    comments: list[CommentInfo]