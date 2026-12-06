"""create player_scores table

Revision ID: 4ca6691a5549
Revises: 4c6f5a005d7d
Create Date: 2026-12-06 17:42:43.281844

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '4ca6691a5549'
down_revision: Union[str, Sequence[str], None] = '4c6f5a005d7d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create games.player_scores: the leaderboard, one row per player.

    Replaces the PlayerScores.json file, so MySQL is the only place scores are stored.
    Schema only: rows are created by the game on a player's first win.
    """
    op.create_table(
        "player_scores",
        sa.Column("player_name", sa.String(50), primary_key=True),
        sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wins", sa.Integer(), nullable=False, server_default="0"),
        # Microsecond precision, so the most recent winner is clear even for close wins
        sa.Column("last_win_at", mysql.DATETIME(fsp=6), nullable=False),
        sa.CheckConstraint("score >= 0", name="ck_player_scores_score_not_negative"),
        sa.CheckConstraint("wins >= 0", name="ck_player_scores_wins_not_negative"),
    )


def downgrade() -> None:
    """Remove the leaderboard table (deletes every player's score)."""
    op.drop_table("player_scores")
