"""move aggregate visit counters into a dedicated table"""

import sqlalchemy as sa

from alembic import op

revision = "0003_short_url_counters"
down_revision = "0002_id_based_codes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "short_url_counters",
        sa.Column(
            "short_url_id",
            sa.Integer(),
            sa.ForeignKey("short_urls.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("visit_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO short_url_counters (short_url_id, visit_count)
            SELECT id, visit_count FROM short_urls
            """
        )
    )
    op.drop_column("short_urls", "visit_count")


def downgrade() -> None:
    op.add_column(
        "short_urls",
        sa.Column("visit_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute(
        sa.text(
            """
            UPDATE short_urls AS urls
            SET visit_count = counters.visit_count
            FROM short_url_counters AS counters
            WHERE counters.short_url_id = urls.id
            """
        )
    )
    op.drop_table("short_url_counters")
