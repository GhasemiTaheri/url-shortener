"""require short codes after pre-insert sequence allocation"""

from alembic import op

revision = "0004_require_short_codes"
down_revision = "0003_short_url_counters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("short_urls") as batch_op:
        batch_op.alter_column("short_code", nullable=False)


def downgrade() -> None:
    with op.batch_alter_table("short_urls") as batch_op:
        batch_op.alter_column("short_code", nullable=True)
