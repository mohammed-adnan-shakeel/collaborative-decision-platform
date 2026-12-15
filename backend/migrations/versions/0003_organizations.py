"""organizations phase: invites, domain verification, ownership transfer

Revision ID: 0003
Revises: 0002
Create Date: 2026-01-03
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column("organizations", sa.Column("pending_transfer_to", UUID,
                  sa.ForeignKey("users.id", ondelete="SET NULL")))
    op.add_column("organizations", sa.Column("pending_transfer_new_role", sa.String(20)))
    op.add_column("organizations", sa.Column("pending_transfer_expires_at", sa.DateTime(timezone=True)))
    op.create_index("ix_organizations_pending_transfer_to",
                    "organizations", ["pending_transfer_to"])

    op.create_table(
        "organization_invites",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_uses", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('reviewer','member','viewer')", name="ck_inv_role"),
        sa.CheckConstraint("used_count <= max_uses", name="ck_inv_used_count"),
        sa.CheckConstraint("max_uses >= 1 AND max_uses <= 100", name="ck_inv_max_uses"),
    )
    op.create_index("ix_invites_org", "organization_invites", ["organization_id"])
    op.create_index("ix_invites_email", "organization_invites", ["email"])

    op.create_table(
        "organization_domain_verifications",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organization_id", UUID, sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("domain", sa.String(255), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('pending','verified','expired','removed')", name="ck_dom_status"),
    )
    op.create_index("ix_dom_org", "organization_domain_verifications", ["organization_id"])
    # Only one verified owner per domain across all orgs
    op.create_index(
        "uq_verified_domain", "organization_domain_verifications",
        [sa.text("lower(domain)")], unique=True,
        postgresql_where=sa.text("status = 'verified'"),
    )


def downgrade() -> None:
    op.drop_index("uq_verified_domain", table_name="organization_domain_verifications")
    op.drop_index("ix_dom_org", table_name="organization_domain_verifications")
    op.drop_table("organization_domain_verifications")
    op.drop_index("ix_invites_email", table_name="organization_invites")
    op.drop_index("ix_invites_org", table_name="organization_invites")
    op.drop_table("organization_invites")
    op.drop_index("ix_organizations_pending_transfer_to", table_name="organizations")
    op.drop_column("organizations", "pending_transfer_expires_at")
    op.drop_column("organizations", "pending_transfer_new_role")
    op.drop_column("organizations", "pending_transfer_to")