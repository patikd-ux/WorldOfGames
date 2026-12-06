"""create users_scores table

Revision ID: 4c6f5a005d7d
Revises:
Create Date: 2026-12-06 14:02:47.802771

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4c6f5a005d7d'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create games.users_scores: one row per score owner.

    The shared total of all games is the row with user_id = 1. Schema only: no rows
    are inserted here (the game creates the row on its first win).
    """
    op.create_table(
        "users_scores",
        sa.Column("user_id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("score >= 0", name="ck_users_scores_score_not_negative"),
    )


def downgrade() -> None:
    """Remove the table (deletes every score in it)."""
    op.drop_table("users_scores")
