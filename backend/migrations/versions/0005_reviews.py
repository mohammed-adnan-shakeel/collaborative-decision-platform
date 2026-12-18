"""reviews: decision_reviews table

Revision ID: 0005
Revises: 0004
Create Date: 2026-01-05
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "decision_reviews",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("decision_id", UUID, sa.ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision_version", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("verdict", sa.String(20), nullable=False),
        sa.Column("comment", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "decision_id", "decision_version", "reviewer_id",
            name="uq_review_once_per_version_per_reviewer",
        ),
        sa.CheckConstraint(
            "verdict IN ('approve','reject','request_changes')", name="ck_review_verdict"
        ),
        sa.CheckConstraint("decision_version >= 1", name="ck_review_version_positive"),
    )
    op.create_index("ix_reviews_decision", "decision_reviews", ["decision_id"])
    op.create_index("ix_reviews_reviewer", "decision_reviews", ["reviewer_id"])
    op.create_index("ix_reviews_decision_created", "decision_reviews",
                    ["decision_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_reviews_decision_created", table_name="decision_reviews")
    op.drop_index("ix_reviews_reviewer", table_name="decision_reviews")
    op.drop_index("ix_reviews_decision", table_name="decision_reviews")
    op.drop_table("decision_reviews")