"""Allow assigning short codes after database-generated IDs."""

from alembic import op


revision = "0002_id_based_codes"
down_revision = "0001_create_url_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("short_urls") as batch_op:
        batch_op.alter_column("short_code", nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("short_urls") as batch_op:
        batch_op.alter_column("short_code", nullable=False)
