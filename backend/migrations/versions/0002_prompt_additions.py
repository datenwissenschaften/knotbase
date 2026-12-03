"""Per-assistant prompt additions.

Two owner-authored texts: one appended to the assistant's system prompt, one appended to every
outgoing visitor message. Both are optional and default to empty.

Revision ID: 0002
Revises: 0001
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A constant server default backfills existing rows, so no read site has to handle NULL.
    op.add_column("chatbots", sa.Column("system_prompt_extra", sa.Text(), nullable=False, server_default=""))
    op.add_column("chatbots", sa.Column("user_prompt_extra", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    op.drop_column("chatbots", "user_prompt_extra")
    op.drop_column("chatbots", "system_prompt_extra")
