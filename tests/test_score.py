import pytest
from sqlalchemy.engine import URL

import MainScores
import Score
from Utils import BAD_RETURN_CODE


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


# ---------- player names (leaderboard) ----------

@pytest.mark.parametrize("raw_name, saved_name", [
    ("  Noa  ", "Noa"),
    ("   ", "Guest"),
    ("", "Guest"),
    ("x" * 60, "x" * 50),
])
def test_player_name_is_normalized(raw_name, saved_name):
    assert Score.normalize_player_name(raw_name) == saved_name


# ---------- database errors (spec task 4: clear error, no silent fallback) ----------

def test_database_down_read_is_an_error_not_zero(database_down):
    assert Score.read_score() == BAD_RETURN_CODE


def test_database_down_win_is_not_recorded(database_down):
    assert Score.add_score(3, "Noa") == BAD_RETURN_CODE


def test_database_down_leaderboard_is_not_available(database_down):
    assert Score.get_leaderboard() is None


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
