"""decisions: decisions, decision_tags, decision_versions

Revision ID: 0004
Revises: 0003
Create Date: 2026-01-04
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "decisions",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence_num", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'draft'")),
        sa.Column("impact", sa.String(20), nullable=False, server_default=sa.text("'medium'")),
        sa.Column("context_md", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("options_md", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("decision_md", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("consequences_md", sa.Text(), nullable=False, server_default=sa.text("''")),
        sa.Column("author_id", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("version_lock", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("public_slug", sa.String(64)),
        sa.Column("published_at", sa.DateTime(timezone=True)),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("supersedes_decision_id", UUID, sa.ForeignKey("decisions.id", ondelete="SET NULL")),
        sa.Column("superseded_by_id", UUID, sa.ForeignKey("decisions.id", ondelete="SET NULL")),
        sa.Column("rejection_reason", sa.Text()),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("rejected_at", sa.DateTime(timezone=True)),
        sa.Column("superseded_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("organization_id", "sequence_num", name="uq_decision_seq"),
        sa.CheckConstraint("status IN ('draft','in_review','accepted','rejected','superseded')", name="ck_decision_status"),
        sa.CheckConstraint("impact IN ('low','medium','high','critical')", name="ck_decision_impact"),
        sa.CheckConstraint("supersedes_decision_id IS NULL OR supersedes_decision_id <> id", name="ck_decision_no_self_supersede"),
        sa.CheckConstraint("superseded_by_id IS NULL OR superseded_by_id <> id", name="ck_decision_no_self_superseded_by"),
        sa.CheckConstraint("status <> 'superseded' OR superseded_by_id IS NOT NULL", name="ck_decision_superseded_has_successor"),
        sa.CheckConstraint("status <> 'accepted' OR superseded_by_id IS NULL", name="ck_decision_accepted_not_superseded"),
        sa.CheckConstraint("current_version >= 0 AND version_lock >= 0", name="ck_decision_versions_nonnegative"),
    )
    op.create_index("ix_decisions_org_status", "decisions", ["organization_id", "status"])
    op.create_index("ix_decisions_org_created", "decisions", ["organization_id", sa.text("created_at DESC")])
    op.create_index("ix_decisions_author", "decisions", ["author_id"])
    op.create_index("ix_decisions_supersedes", "decisions", ["supersedes_decision_id"])
    op.create_index("ix_decisions_superseded_by", "decisions", ["superseded_by_id"])
    op.create_index("uq_decisions_public_slug", "decisions", ["public_slug"], unique=True,
                    postgresql_where=sa.text("public_slug IS NOT NULL"))

    op.create_table(
        "decision_tags",
        sa.Column("decision_id", UUID, sa.ForeignKey("decisions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("tag", sa.String(50), primary_key=True),
    )
    op.create_index("ix_decision_tags_tag", "decision_tags", ["tag"])

    op.create_table(
        "decision_versions",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("decision_id", UUID, sa.ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("content_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("change_reason", sa.String(100), nullable=False, server_default=sa.text("'submitted'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("decision_id", "version_number", name="uq_decision_version"),
    )
    op.create_index("ix_decision_versions_decision", "decision_versions", ["decision_id"])


def downgrade() -> None:
    op.drop_index("ix_decision_versions_decision", table_name="decision_versions")
    op.drop_table("decision_versions")
    op.drop_index("ix_decision_tags_tag", table_name="decision_tags")
    op.drop_table("decision_tags")
    op.drop_index("uq_decisions_public_slug", table_name="decisions")
    op.drop_index("ix_decisions_superseded_by", table_name="decisions")
    op.drop_index("ix_decisions_supersedes", table_name="decisions")
    op.drop_index("ix_decisions_author", table_name="decisions")
    op.drop_index("ix_decisions_org_created", table_name="decisions")
    op.drop_index("ix_decisions_org_status", table_name="decisions")
    op.drop_table("decisions")