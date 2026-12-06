import json
import os

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from Database import get_db_url
from Utils import BAD_RETURN_CODE, PLAYER_SCORES_FILE_PATH

# The shared total of all games is one row in games.users_scores
SHARED_SCORE_ID = 1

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


def write_text_atomic(path, text_content):
    # Write to a side file first, then swap it in with one atomic step.
    # The real file always holds the old or the new content, never a half-written one.
    temp_path = path.with_name(path.name + ".tmp")
    try:
        temp_path.write_text(text_content, encoding="utf-8")
        os.replace(temp_path, path)
    except OSError:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def is_valid_player_data(data):
    if not isinstance(data, dict) or not isinstance(data.get("players"), dict):
        return False
    for stats in data["players"].values():
        if not isinstance(stats, dict):
            return False
        for key in ("score", "wins"):
            value = stats.get(key)
            if type(value) is not int or value < 0:
                return False
    return True


def read_player_scores():
    try:
        content = PLAYER_SCORES_FILE_PATH.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"last_player": None, "players": {}}
    except OSError:
        print(f"Error: could not read the player scores file {PLAYER_SCORES_FILE_PATH}.")
        return None
    try:
        data = json.loads(content)
    except ValueError:
        data = None
    if not is_valid_player_data(data):
        print(f"Error: the player scores file {PLAYER_SCORES_FILE_PATH} is not valid. "
              "The file was left unchanged.")
        return None
    return data


def write_player_scores(data):
    try:
        write_text_atomic(PLAYER_SCORES_FILE_PATH,
                          json.dumps(data, indent=2, ensure_ascii=False))
    except OSError:
        print(f"Error: could not save the player scores to {PLAYER_SCORES_FILE_PATH}.")
        return False
    return True


def add_player_points(player_name, points):
    data = read_player_scores()
    if data is None:
        return False
    name = player_name.strip() or "Guest"
    stats = data["players"].setdefault(name, {"score": 0, "wins": 0})
    stats["score"] += points
    stats["wins"] += 1
    data["last_player"] = name
    return write_player_scores(data)


def add_score(difficulty, player_name=None):
    points = get_points_for_win(difficulty)
    try:
        # One transaction: commit on success, rollback on any error
        with get_engine().begin() as connection:
            # Atomic increment inside MySQL: creates the row on the first win, otherwise
            # adds to it. Two wins at the same moment can never overwrite each other.
            connection.execute(
                text("INSERT INTO users_scores (user_id, score) VALUES (:user_id, :points) "
                     "ON DUPLICATE KEY UPDATE score = score + :points"),
                {"user_id": SHARED_SCORE_ID, "points": points},
            )
            new_score = connection.execute(
                text("SELECT score FROM users_scores WHERE user_id = :user_id"),
                {"user_id": SHARED_SCORE_ID},
            ).scalar()
    except (SQLAlchemyError, RuntimeError) as error:
        print(f"Error: could not save the score to the database: {short_error(error)}. "
              "The points were not recorded.")
        return BAD_RETURN_CODE
    if player_name is not None:
        add_player_points(player_name, points)
    return new_score


def get_leaderboard():
    data = read_player_scores()
    if data is None:
        return None
    ranking = sorted(data["players"].items(),
                     key=lambda item: (-item[1]["score"], item[0].lower()))
    rows = [{"rank": rank, "name": name, "score": stats["score"], "wins": stats["wins"]}
            for rank, (name, stats) in enumerate(ranking, start=1)]
    return {"rows": rows, "last_player": data.get("last_player")}
