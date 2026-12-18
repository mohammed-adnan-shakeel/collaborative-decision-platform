import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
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


class Decision(Base):
    __tablename__ = "decisions"
    __table_args__ = (
        UniqueConstraint("organization_id", "sequence_num", name="uq_decision_seq"),
        CheckConstraint("status IN ('draft','in_review','accepted','rejected','superseded')", name="ck_decision_status"),
        CheckConstraint("impact IN ('low','medium','high','critical')", name="ck_decision_impact"),
        CheckConstraint("supersedes_decision_id IS NULL OR supersedes_decision_id <> id", name="ck_decision_no_self_supersede"),
        CheckConstraint("superseded_by_id IS NULL OR superseded_by_id <> id", name="ck_decision_no_self_superseded_by"),
        CheckConstraint("status <> 'superseded' OR superseded_by_id IS NOT NULL", name="ck_decision_superseded_has_successor"),
        CheckConstraint("status <> 'accepted' OR superseded_by_id IS NULL", name="ck_decision_accepted_not_superseded"),
        CheckConstraint("current_version >= 0 AND version_lock >= 0", name="ck_decision_versions_nonnegative"),
        Index("ix_decisions_org_status", "organization_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    organization_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    sequence_num: Mapped[int] = mapped_column(BigInteger, nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'draft'"))
    impact: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'medium'"))
    context_md: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    options_md: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    decision_md: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    consequences_md: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    author_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    version_lock: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    public_slug: Mapped[str | None] = mapped_column(String(64))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    supersedes_decision_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("decisions.id", ondelete="SET NULL"))
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("decisions.id", ondelete="SET NULL"))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))