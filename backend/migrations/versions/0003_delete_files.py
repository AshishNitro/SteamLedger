"""delete an uploaded file: a status for it, and the file that each event came from"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    _allow_statuses("'queued', 'importing', 'imported', 'failed', 'deleting'")
    _refuse_repeats_unless("status NOT IN ('failed', 'deleting')")
    op.add_column("event", sa.Column("data_file_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_event_data_file_id"), "event", "data_file", ["data_file_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index(op.f("ix_event_data_file_id"), "event", ["data_file_id"])


def downgrade() -> None:
    op.drop_column("event", "data_file_id")
    _refuse_repeats_unless("status <> 'failed'")
    _allow_statuses("'queued', 'importing', 'imported', 'failed'")


def _allow_statuses(statuses: str) -> None:
    op.drop_constraint(op.f("ck_data_file_status_known"), "data_file")
    op.create_check_constraint(op.f("ck_data_file_status_known"), "data_file", f"status IN ({statuses})")


def _refuse_repeats_unless(condition: str) -> None:
    op.drop_index("uq_data_file_content", "data_file")
    op.create_index(
        "uq_data_file_content",
        "data_file",
        ["column_id", "kind", "sha256"],
        unique=True,
        postgresql_where=sa.text(condition),
    )
