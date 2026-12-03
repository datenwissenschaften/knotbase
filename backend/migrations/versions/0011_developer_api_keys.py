"""Add per-assistant developer API keys.

Revision ID: 0011
Revises: 0010
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("chatbots") as batch_op:
        batch_op.add_column(sa.Column("developer_api_key_hash", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("developer_api_key_prefix", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("developer_api_key_created_at", sa.DateTime(), nullable=True))
        batch_op.create_index("ux_chatbots_developer_api_key_hash", ["developer_api_key_hash"], unique=True)


def downgrade() -> None:
    with op.batch_alter_table("chatbots") as batch_op:
        batch_op.drop_index("ux_chatbots_developer_api_key_hash")
        batch_op.drop_column("developer_api_key_created_at")
        batch_op.drop_column("developer_api_key_prefix")
        batch_op.drop_column("developer_api_key_hash")
