"""Add per-assistant WhatsApp Cloud API configuration and webhook receipts.

Revision ID: 0004
Revises: 0003
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("chatbots", sa.Column("whatsapp_phone_number_id", sa.String(), nullable=False, server_default=""))
    op.add_column("chatbots", sa.Column("whatsapp_access_token", sa.Text(), nullable=False, server_default=""))
    op.add_column("chatbots", sa.Column("whatsapp_app_secret", sa.Text(), nullable=False, server_default=""))
    op.add_column("chatbots", sa.Column("whatsapp_verify_token", sa.Text(), nullable=False, server_default=""))
    op.create_table(
        "whatsapp_message_receipts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("chatbot_id", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["chatbot_id"], ["chatbots.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("whatsapp_message_receipts")
    op.drop_column("chatbots", "whatsapp_verify_token")
    op.drop_column("chatbots", "whatsapp_app_secret")
    op.drop_column("chatbots", "whatsapp_access_token")
    op.drop_column("chatbots", "whatsapp_phone_number_id")
