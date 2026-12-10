"""Add order tracking dates and private order messages."""

import sqlalchemy as sa
from alembic import op

revision = "32e84da5a3b7"
down_revision = "8588bb54f946"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("orders", sa.Column("placed_at", sa.DateTime(), nullable=True))
    op.add_column("orders", sa.Column("status_updated_at", sa.DateTime(), nullable=True))
    op.create_table(
        "order_messages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("sender_role", sa.String(10), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_order_messages_order_id", "order_messages", ["order_id"])


def downgrade():
    op.drop_index("ix_order_messages_order_id", table_name="order_messages")
    op.drop_table("order_messages")
    op.drop_column("orders", "status_updated_at")
    op.drop_column("orders", "placed_at")

