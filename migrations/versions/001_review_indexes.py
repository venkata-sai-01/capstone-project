"""Index history queries on an initialized project database."""

from alembic import op

revision = "001_review_indexes"
down_revision = None


def upgrade():
    op.create_index(
        "ix_appeals_created", "violation_appeals", ["created_at"], if_not_exists=True
    )
    op.create_index(
        "ix_evidence_accessed",
        "evidence_access_log",
        ["accessed_at"],
        if_not_exists=True,
    )


def downgrade():
    op.drop_index(
        "ix_evidence_accessed", table_name="evidence_access_log", if_exists=True
    )
    op.drop_index("ix_appeals_created", table_name="violation_appeals", if_exists=True)
