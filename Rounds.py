import json
import uuid

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from Score import add_points, get_engine, get_points_for_win, normalize_player_name, short_error

# Same values as the CHECK constraints in the game_rounds migration
GAMES = ("guess", "memory", "currency")
MIN_DIFFICULTY = 1
MAX_DIFFICULTY = 5


class RoundStoreError(Exception):
    """A round could not be saved or read because the database failed."""


def to_json(value):
    # Decimal values (currency amounts) are stored as text, so no precision is lost
    return json.dumps(value, default=str)


def from_json(value):
    # The MySQL driver returns JSON columns as text
    if value is None:
        return None
    return json.loads(value) if isinstance(value, (str, bytes)) else value


def create_round(game, difficulty, player_name, secret):
    """Start a round and keep its secret answer on the server. Returns the round id."""
    if game not in GAMES:
        raise ValueError(f"unknown game: {game}")
    if not isinstance(difficulty, int) or not MIN_DIFFICULTY <= difficulty <= MAX_DIFFICULTY:
        raise ValueError(f"difficulty must be a whole number from {MIN_DIFFICULTY} to {MAX_DIFFICULTY}")
    # Random and unguessable: the only round data the browser ever sees
    round_id = uuid.uuid4().hex
    try:
        with get_engine().begin() as connection:
            connection.execute(
                text("INSERT INTO game_rounds (round_id, game, difficulty, player_name, secret) "
                     "VALUES (:round_id, :game, :difficulty, :player_name, :secret)"),
                {"round_id": round_id, "game": game, "difficulty": difficulty,
                 "player_name": normalize_player_name(player_name), "secret": to_json(secret)},
            )
    except (SQLAlchemyError, RuntimeError) as error:
        raise RoundStoreError(f"could not start the round: {short_error(error)}") from error
    return round_id


def get_round(round_id):
    """Return the round as a dict, or None if there is no round with this id."""
    try:
        with get_engine().connect() as connection:
            row = connection.execute(
                text("SELECT round_id, game, difficulty, player_name, secret, answer, "
                     "status, points, shown_at FROM game_rounds WHERE round_id = :round_id"),
                {"round_id": round_id},
            ).mappings().first()
    except (SQLAlchemyError, RuntimeError) as error:
        raise RoundStoreError(f"could not read the round: {short_error(error)}") from error
    if row is None:
        return None
    game_round = dict(row)
    game_round["secret"] = from_json(row["secret"])
    game_round["answer"] = from_json(row["answer"])
    return game_round


def mark_shown(round_id):
    """Record that the Memory sequence was shown. True only the first time, for an open round.

    One atomic UPDATE: if two requests arrive together, only one of them gets True.
    """
    try:
        with get_engine().begin() as connection:
            result = connection.execute(
                text("UPDATE game_rounds SET shown_at = NOW(6) "
                     "WHERE round_id = :round_id AND shown_at IS NULL AND status = 'open'"),
                {"round_id": round_id},
            )
    except (SQLAlchemyError, RuntimeError) as error:
        raise RoundStoreError(f"could not update the round: {short_error(error)}") from error
    return result.rowcount == 1


def finish_round(round_id, won, answer):
    """Finish a round exactly once. Returns a result dict, or None for an unknown round.

    The row is locked (FOR UPDATE) so two submits of the same round run one after
    the other: the first finishes it, the second sees it already finished and awards
    nothing. The points come from the difficulty stored on the server, and they are
    added in the same transaction that closes the round: both are saved, or neither.
    """
    try:
        with get_engine().begin() as connection:
            row = connection.execute(
                text("SELECT difficulty, player_name, status, points FROM game_rounds "
                     "WHERE round_id = :round_id FOR UPDATE"),
                {"round_id": round_id},
            ).mappings().first()
            if row is None:
                return None
            if row["status"] != "open":
                return {"status": row["status"], "points": row["points"],
                        "already_finished": True, "new_score": None}
            status = "won" if won else "lost"
            points = get_points_for_win(row["difficulty"]) if won else 0
            connection.execute(
                text("UPDATE game_rounds SET status = :status, points = :points, "
                     "answer = :answer, finished_at = NOW(6) "
                     "WHERE round_id = :round_id AND status = 'open'"),
                {"status": status, "points": points, "answer": to_json(answer),
                 "round_id": round_id},
            )
            new_score = add_points(connection, row["difficulty"], row["player_name"]) if won else None
    except (SQLAlchemyError, RuntimeError) as error:
        raise RoundStoreError(f"could not save the result: {short_error(error)}. "
                              "The points were not recorded.") from error
    return {"status": status, "points": points, "already_finished": False, "new_score": new_score}
