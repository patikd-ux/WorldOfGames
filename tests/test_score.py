import json

import pytest
from sqlalchemy.engine import URL

import MainScores
import Score
from Utils import BAD_RETURN_CODE


@pytest.fixture
def players_file(tmp_path, monkeypatch):
    # Point the leaderboard at an empty file in a temporary folder: real data is never touched.
    path = tmp_path / "PlayerScores.json"
    monkeypatch.setattr(Score, "PLAYER_SCORES_FILE_PATH", path)
    return path


@pytest.fixture
def database_down(monkeypatch):
    # A database address where nothing listens (port 1): every connection is refused at once.
    # A real connection error, without needing MySQL for the unit tests.
    monkeypatch.setattr(Score, "_engine", None)
    monkeypatch.setattr(Score, "get_db_url", lambda: URL.create(
        "mysql+pymysql", username="test", password="test",
        host="127.0.0.1", port=1, database="games"))


# ---------- points formula (spec: same formula as before) ----------

@pytest.mark.parametrize("difficulty, points", [(1, 8), (2, 11), (3, 14), (4, 17), (5, 20)])
def test_points_for_win(difficulty, points):
    assert Score.get_points_for_win(difficulty) == points


# ---------- database errors (spec task 4: clear error, no silent fallback) ----------

def test_database_down_read_is_an_error_not_zero(database_down):
    assert Score.read_score() == BAD_RETURN_CODE


def test_database_down_win_is_not_recorded_anywhere(database_down, players_file):
    assert Score.add_score(3, "Noa") == BAD_RETURN_CODE
    # The leaderboard is not updated for points that were never saved
    assert not players_file.exists()


def test_missing_db_setting_is_an_error(monkeypatch):
    monkeypatch.setattr(Score, "_engine", None)
    monkeypatch.delenv("MYSQL_USER", raising=False)
    assert Score.read_score() == BAD_RETURN_CODE


# ---------- score page ----------

def test_score_page_shows_the_score(monkeypatch):
    monkeypatch.setattr(MainScores, "read_score", lambda: 34)
    monkeypatch.setattr(MainScores, "get_leaderboard", lambda: None)
    response = MainScores.app.test_client().get("/")
    assert response.status_code == 200
    assert b'id="score">34<' in response.data


def test_score_page_reports_database_error_with_500(monkeypatch):
    monkeypatch.setattr(MainScores, "read_score", lambda: BAD_RETURN_CODE)
    response = MainScores.app.test_client().get("/")
    assert response.status_code == 500
    assert b"not available" in response.data


# ---------- leaderboard (addition beyond the spec) ----------

def test_leaderboard_ranks_by_score_then_name(players_file):
    Score.add_player_points("Daniel", 20)
    Score.add_player_points("Noa", 14)
    Score.add_player_points("Avi", 14)
    board = Score.get_leaderboard()
    assert [(row["rank"], row["name"], row["score"]) for row in board["rows"]] == [
        (1, "Daniel", 20), (2, "Avi", 14), (3, "Noa", 14)]
    assert board["last_player"] == "Avi"


def test_wins_are_counted_per_player(players_file):
    Score.add_player_points("Noa", 8)
    Score.add_player_points("Noa", 11)
    row = Score.get_leaderboard()["rows"][0]
    assert (row["name"], row["score"], row["wins"]) == ("Noa", 19, 2)


def test_blank_name_is_guest(players_file):
    Score.add_player_points("   ", 8)
    assert [row["name"] for row in Score.get_leaderboard()["rows"]] == ["Guest"]


def test_broken_leaderboard_is_reported_and_left_unchanged(players_file):
    broken = json.dumps({"players": {"Noa": {"score": True, "wins": 1}}})
    players_file.write_text(broken, encoding="utf-8")
    assert Score.add_player_points("Noa", 14) is False
    assert Score.get_leaderboard() is None
    assert players_file.read_text(encoding="utf-8") == broken


def test_failed_leaderboard_write_keeps_the_old_file(players_file):
    Score.add_player_points("Noa", 8)
    before = players_file.read_text(encoding="utf-8")
    # A folder with the side file's name makes the atomic write fail
    players_file.with_name(players_file.name + ".tmp").mkdir()
    assert Score.add_player_points("Noa", 11) is False
    assert players_file.read_text(encoding="utf-8") == before
