"""create game_rounds table

Revision ID: 1a0ec15cfaf1
Revises: 4ca6691a5549
Create Date: 2026-12-07 10:00:00      # any date/time is fine, e.g. 2026-12-07 20:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql


# revision identifiers, used by Alembic.
revision: str = '1a0ec15cfaf1'
down_revision: Union[str, Sequence[str], None] = '4ca6691a5549'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create games.game_rounds: one row per web game round.

    The secret answer (number, sequence, correct ILS amount) stays here on the server
    and is never sent to the browser. A round is finished once: status goes from
    'open' to 'won' or 'lost' in one atomic UPDATE, so a refresh or a resubmitted
    answer cannot score twice. Stored in MySQL, not in the web app's memory, so any
    app instance can finish any round.
    """
    op.create_table(
        "game_rounds",
        # Random uuid4 hex: the only round data the browser ever sees
        sa.Column("round_id", sa.CHAR(32), primary_key=True),
        sa.Column("game", sa.String(20), nullable=False),
        sa.Column("difficulty", sa.Integer(), nullable=False),
        sa.Column("player_name", sa.String(50), nullable=False),
        # The correct answer, kept on the server
        sa.Column("secret", sa.JSON(), nullable=False),
        # What the player submitted, so the result page can be shown again on refresh
        sa.Column("answer", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(10), nullable=False, server_default="open"),
        sa.Column("points", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", mysql.DATETIME(fsp=6), nullable=False,
                  server_default=sa.text("CURRENT_TIMESTAMP(6)")),
        # Memory game: when the sequence was shown, so it is shown only once
        sa.Column("shown_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.Column("finished_at", mysql.DATETIME(fsp=6), nullable=True),
        sa.CheckConstraint("game IN ('guess', 'memory', 'currency')", name="ck_game_rounds_game"),
        sa.CheckConstraint("difficulty BETWEEN 1 AND 5", name="ck_game_rounds_difficulty"),
        sa.CheckConstraint("status IN ('open', 'won', 'lost')", name="ck_game_rounds_status"),
        sa.CheckConstraint("points >= 0", name="ck_game_rounds_points_not_negative"),
    )


def downgrade() -> None:
    """Remove the rounds table (deletes the round history, not the scores)."""
    op.drop_table("game_rounds")
