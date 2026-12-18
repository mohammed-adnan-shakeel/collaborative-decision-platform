"""collaboration: decision_comments + decisions.search_vector

Revision ID: 0006
Revises: 0005
Create Date: 2026-01-06
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    # Full-text search vector (generated, always in sync with content)
    op.execute(
        """
        ALTER TABLE decisions
        ADD COLUMN search_vector tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
            setweight(to_tsvector('english', coalesce(context_md, '')), 'B') ||
            setweight(to_tsvector('english', coalesce(options_md, '')), 'C') ||
            setweight(to_tsvector('english', coalesce(decision_md, '')), 'B') ||
            setweight(to_tsvector('english', coalesce(consequences_md, '')), 'C')
        ) STORED
        """
    )
    op.create_index(
        "ix_decisions_search_vector", "decisions", ["search_vector"],
        postgresql_using="gin",
    )

    # Threaded discussion comments
    op.create_table(
        "decision_comments",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("decision_id", UUID, sa.ForeignKey("decisions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parent_comment_id", UUID, sa.ForeignKey("decision_comments.id", ondelete="CASCADE")),
        sa.Column("author_id", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.CheckConstraint("char_length(body) >= 1", name="ck_comment_body_nonempty"),
    )
    op.create_index("ix_comments_decision", "decision_comments", ["decision_id"])
    op.create_index("ix_comments_parent", "decision_comments", ["parent_comment_id"])


def downgrade() -> None:
    op.drop_index("ix_comments_parent", table_name="decision_comments")
    op.drop_index("ix_comments_decision", table_name="decision_comments")
    op.drop_table("decision_comments")
    op.drop_index("ix_decisions_search_vector", table_name="decisions")
    op.execute("ALTER TABLE decisions DROP COLUMN search_vector")