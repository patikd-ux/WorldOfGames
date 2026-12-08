from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from Database import get_db_url
from Utils import BAD_RETURN_CODE

# The shared total of all games is one row in games.users_scores
SHARED_SCORE_ID = 1

# Same length as player_scores.player_name in the migration
PLAYER_NAME_MAX_LENGTH = 50

# One engine (connection pool) per process, created on first use
_engine = None


def get_engine():
    global _engine
    if _engine is None:
        # pool_pre_ping: test a pooled connection before using it (MySQL may have restarted)
        _engine = create_engine(get_db_url(), pool_pre_ping=True,
                                connect_args={"connect_timeout": 5})
    return _engine


def short_error(error):
    # SQLAlchemy errors span several lines; the first one says what went wrong
    return str(error).splitlines()[0]


def get_points_for_win(difficulty):
    return (difficulty * 3) + 5


def normalize_player_name(player_name):
    # Trim spaces, cut to the column length, and use "Guest" for an empty name
    name = player_name.strip()[:PLAYER_NAME_MAX_LENGTH].strip()
    return name or "Guest"


def read_score():
    # No row yet means no wins yet: the score is 0.
    # A database that cannot be reached is an error, never a silent 0.
    try:
        with get_engine().connect() as connection:
            score = connection.execute(
                text("SELECT score FROM users_scores WHERE user_id = :user_id"),
                {"user_id": SHARED_SCORE_ID},
            ).scalar()
    except (SQLAlchemyError, RuntimeError) as error:
        print(f"Error: could not read the score from the database: {short_error(error)}")
        return BAD_RETURN_CODE
    return 0 if score is None else score


def add_points(connection, difficulty, player_name=None):
    """Add the points of one win, using the caller's open transaction.

    Returns the new shared total. Raises SQLAlchemyError on failure; the caller's
    transaction then rolls back, so nothing is half saved. The web game calls this
    inside the same transaction that marks the round as finished.
    """
    points = get_points_for_win(difficulty)
    # Atomic increments inside MySQL: each statement creates the row on the first
    # win, otherwise adds to it. Wins at the same moment never overwrite each other.
    connection.execute(
        text("INSERT INTO users_scores (user_id, score) VALUES (:user_id, :points) "
             "ON DUPLICATE KEY UPDATE score = score + :points"),
        {"user_id": SHARED_SCORE_ID, "points": points},
    )
    if player_name is not None:
        connection.execute(
            text("INSERT INTO player_scores (player_name, score, wins, last_win_at) "
                 "VALUES (:name, :points, 1, NOW(6)) "
                 "ON DUPLICATE KEY UPDATE score = score + :points, wins = wins + 1, "
                 "last_win_at = NOW(6)"),
            {"name": normalize_player_name(player_name), "points": points},
        )
    return connection.execute(
        text("SELECT score FROM users_scores WHERE user_id = :user_id"),
        {"user_id": SHARED_SCORE_ID},
    ).scalar()


def add_score(difficulty, player_name=None):
    try:
        # One transaction: the total and the player's row are saved together or not at all
        with get_engine().begin() as connection:
            new_score = add_points(connection, difficulty, player_name)
    except (SQLAlchemyError, RuntimeError) as error:
        print(f"Error: could not save the score to the database: {short_error(error)}. "
              "The points were not recorded.")
        return BAD_RETURN_CODE
    return new_score


def get_leaderboard():
    # Players ranked by score, then by name; the last player is the most recent winner
    try:
        with get_engine().connect() as connection:
            players = connection.execute(
                text("SELECT player_name, score, wins FROM player_scores "
                     "ORDER BY score DESC, player_name"),
            ).all()
            last_player = connection.execute(
                text("SELECT player_name FROM player_scores "
                     "ORDER BY last_win_at DESC LIMIT 1"),
            ).scalar()
    except (SQLAlchemyError, RuntimeError) as error:
        print(f"Error: could not read the leaderboard from the database: {short_error(error)}")
        return None
    rows = [{"rank": rank, "name": name, "score": score, "wins": wins}
            for rank, (name, score, wins) in enumerate(players, start=1)]
    return {"rows": rows, "last_player": last_player}
