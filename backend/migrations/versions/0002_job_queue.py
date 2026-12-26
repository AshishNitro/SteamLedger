"""job queue tables

A later Procrastinate release can need schema changes. Its package ships them as SQL files:
run `procrastinate schema --migrations-path` and add each new file as a migration here.
"""

from alembic import op
from procrastinate.schema import SchemaManager

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The script has many statements and % signs, so it goes straight to the driver.
    op.get_bind().connection.driver_connection.execute(SchemaManager.get_schema())


def downgrade() -> None:
    raise NotImplementedError("Restore a backup to remove the job queue.")
