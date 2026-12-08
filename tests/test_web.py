import json
from decimal import Decimal

import pytest

import CurrencyRouletteGame
import GuessGame
import MainWeb
import MemoryGame
import Rounds
import Score


class FakeRounds:
    """In-memory stand-in for the Rounds module: tests the web flow without MySQL.

    Same rules as the real module: a round is finished once, and the Memory sequence
    is shown once. The real atomic SQL is checked against MySQL, not here.
    """
    MIN_DIFFICULTY = Rounds.MIN_DIFFICULTY
    MAX_DIFFICULTY = Rounds.MAX_DIFFICULTY

    def __init__(self):
        self.rounds = {}
        self.awarded = 0

    def create_round(self, game, difficulty, player_name, secret):
        round_id = f"round{len(self.rounds) + 1}"
        self.rounds[round_id] = {
            "round_id": round_id, "game": game, "difficulty": difficulty,
            "player_name": Score.normalize_player_name(player_name),
            # Through JSON like the real table: Decimal values come back as text
            "secret": json.loads(Rounds.to_json(secret)),
            "answer": None, "status": "open", "points": 0, "shown": False,
        }
        return round_id

    def get_round(self, round_id):
        game_round = self.rounds.get(round_id)
        return dict(game_round) if game_round else None

    def mark_shown(self, round_id):
        game_round = self.rounds[round_id]
        if game_round["shown"] or game_round["status"] != "open":
            return False
        game_round["shown"] = True
        return True

    def finish_round(self, round_id, won, answer):
        game_round = self.rounds.get(round_id)
        if game_round is None:
            return None
        if game_round["status"] != "open":
            return {"status": game_round["status"], "points": game_round["points"],
                    "already_finished": True, "new_score": None}
        game_round["status"] = "won" if won else "lost"
        game_round["points"] = Score.get_points_for_win(game_round["difficulty"]) if won else 0
        game_round["answer"] = json.loads(Rounds.to_json(answer))
        self.awarded += game_round["points"]
        return {"status": game_round["status"], "points": game_round["points"],
                "already_finished": False, "new_score": self.awarded}


@pytest.fixture
def rounds(monkeypatch):
    fake = FakeRounds()
    monkeypatch.setattr(MainWeb, "Rounds", fake)
    # Known answers, in the tests only; the game rules themselves are unchanged
    monkeypatch.setattr(GuessGame, "generate_number", lambda difficulty: 2)
    monkeypatch.setattr(MemoryGame, "generate_sequence", lambda difficulty: [13, 87])
    monkeypatch.setattr(CurrencyRouletteGame, "generate_amount", lambda: 10)
    monkeypatch.setattr(CurrencyRouletteGame, "get_exchange_rate", lambda url: Decimal("3.75"))
    return fake


@pytest.fixture
def client():
    return MainWeb.app.test_client()


def start_round(client, game, difficulty):
    response = client.post("/gamepicker", data={"name": "Tester", "game": game,
                                                "difficulty": str(difficulty)})
    assert response.status_code == 303
    return response.headers["Location"]


# ---------- intro and game picker ----------

def test_intro_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Welcome" in response.data


def test_game_picker_lists_the_three_games(client):
    response = client.get("/gamepicker?name=Noa")
    assert response.status_code == 200
    for title in (b"Memory Game", b"Guess Game", b"Currency Roulette"):
        assert title in response.data


@pytest.mark.parametrize("game, difficulty", [
    ("chess", "1"), ("guess", "0"), ("guess", "6"), ("guess", "abc"), ("", ""),
])
def test_game_picker_rejects_bad_choices(client, rounds, game, difficulty):
    response = client.post("/gamepicker", data={"name": "Tester", "game": game,
                                                "difficulty": difficulty})
    assert response.status_code == 400
    assert rounds.rounds == {}


# ---------- Guess Game ----------

def test_guess_win_is_counted_once(client, rounds):
    page = start_round(client, "guess", 3)
    response = client.post(page, data={"guess": "2"})
    assert response.status_code == 303
    result_page = response.headers["Location"]
    # The same answer again: back to the saved result, no new points
    assert client.post(page, data={"guess": "2"}).headers["Location"] == result_page
    for _ in range(3):
        response = client.get(result_page)
        assert response.status_code == 200
        assert b"You won!" in response.data
    assert rounds.awarded == 14


def test_guess_loss_gives_no_points(client, rounds):
    page = start_round(client, "guess", 3)
    result_page = client.post(page, data={"guess": "1"}).headers["Location"]
    assert b"Sorry, you lost" in client.get(result_page).data
    assert rounds.awarded == 0


@pytest.mark.parametrize("guess", ["abc", "0", "4", "", "2.5"])
def test_guess_invalid_input_is_rejected(client, rounds, guess):
    page = start_round(client, "guess", 3)
    assert client.post(page, data={"guess": guess}).status_code == 400
    assert rounds.rounds["round1"]["status"] == "open"


# ---------- Memory Game ----------

def test_memory_sequence_is_sent_once_and_not_cached(client, rounds):
    page = start_round(client, "memory", 2)
    first = client.get(page)
    assert b"13 87" in first.data
    assert first.headers["Cache-Control"] == "no-store"
    second = client.get(page)
    assert b"13 87" not in second.data
    assert b'id="sequence"' not in second.data
    assert b"already shown" in second.data


def test_memory_win_and_invalid_answer(client, rounds):
    page = start_round(client, "memory", 2)
    client.get(page)
    invalid = client.post(page, data={"numbers": "13"})
    assert invalid.status_code == 400
    assert b"13 87" not in invalid.data
    result_page = client.post(page, data={"numbers": "13 87"}).headers["Location"]
    assert b"You won!" in client.get(result_page).data
    assert rounds.awarded == 11


# ---------- Currency Roulette ----------

def test_currency_page_shows_only_the_amount(client, rounds):
    response = client.get(start_round(client, "currency", 1))
    assert b'id="amount">10<' in response.data
    # Neither the correct value (37.50) nor the rate (3.75) reaches the browser
    assert b"37.5" not in response.data
    assert b"3.75" not in response.data


@pytest.mark.parametrize("difficulty, guess, status", [
    (1, "41.50", "won"), (1, "41.51", "lost"),    # 37.50 +- 4
    (5, "37.50", "won"), (5, "37.51", "lost"),    # 37.50 +- 0: exact only
])
def test_currency_uses_the_original_interval(client, rounds, difficulty, guess, status):
    page = start_round(client, "currency", difficulty)
    client.post(page, data={"guess": guess})
    assert rounds.rounds["round1"]["status"] == status


@pytest.mark.parametrize("guess", ["abc", "-1", "nan", "1e999", ""])
def test_currency_invalid_input_is_rejected(client, rounds, guess):
    page = start_round(client, "currency", 1)
    assert client.post(page, data={"guess": guess}).status_code == 400
    assert rounds.rounds["round1"]["status"] == "open"


def test_currency_api_failure_starts_no_round(client, rounds, monkeypatch):
    def api_down(url):
        raise CurrencyRouletteGame.ExchangeRateError("could not retrieve the USD to ILS exchange rate")
    monkeypatch.setattr(CurrencyRouletteGame, "get_exchange_rate", api_down)
    response = client.post("/gamepicker", data={"name": "Tester", "game": "currency",
                                                "difficulty": "1"})
    assert response.status_code == 503
    assert b"could not retrieve" in response.data
    assert rounds.rounds == {}


# ---------- errors ----------

def test_unknown_round_is_404(client, rounds):
    assert client.get("/guessgame/nosuchround").status_code == 404
    assert client.get("/result/nosuchround").status_code == 404


def test_round_of_another_game_is_404(client, rounds):
    page = start_round(client, "guess", 1)
    assert client.get(page.replace("guessgame", "memorygame")).status_code == 404


def test_database_down_is_a_clear_503(client, database_down):
    # The real Rounds module, against a database address where nothing listens
    response = client.post("/gamepicker", data={"name": "Tester", "game": "guess",
                                                "difficulty": "1"})
    assert response.status_code == 503
    assert b"database is not available" in response.data
