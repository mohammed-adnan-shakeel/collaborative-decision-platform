import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class DecisionReview(Base):
    __tablename__ = "decision_reviews"
    __table_args__ = (
        UniqueConstraint(
            "decision_id", "decision_version", "reviewer_id",
            name="uq_review_once_per_version_per_reviewer",
        ),
        CheckConstraint(
            "verdict IN ('approve','reject','request_changes')", name="ck_review_verdict"
        ),
        CheckConstraint("decision_version >= 1", name="ck_review_version_positive"),
        Index("ix_reviews_decision", "decision_id"),
        Index("ix_reviews_reviewer", "reviewer_id"),
        Index("ix_reviews_decision_created", "decision_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    decision_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False)
    decision_version: Mapped[int] = mapped_column(Integer, nullable=False)
    reviewer_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())