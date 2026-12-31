"""create URL and visit tables"""

from alembic import op
import sqlalchemy as sa

revision = "0001_create_url_tables"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "short_urls",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("original_url", sa.Text(), nullable=False),
        sa.Column("short_code", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("visit_count", sa.Integer(), server_default="0", nullable=False),
        sa.UniqueConstraint("original_url"),
        sa.UniqueConstraint("short_code"),
    )
    op.create_index("ix_short_urls_original_url", "short_urls", ["original_url"])
    op.create_index("ix_short_urls_short_code", "short_urls", ["short_code"])
    op.create_table(
        "visits",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "short_url_id",
            sa.Integer(),
            sa.ForeignKey("short_urls.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column(
            "visited_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_visits_short_url_id", "visits", ["short_url_id"])


def downgrade() -> None:
    op.drop_index("ix_visits_short_url_id", table_name="visits")
    op.drop_table("visits")
    op.drop_index("ix_short_urls_short_code", table_name="short_urls")
    op.drop_index("ix_short_urls_original_url", table_name="short_urls")
    op.drop_table("short_urls")
