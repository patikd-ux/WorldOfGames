import os
from decimal import Decimal

from flask import Flask, abort, make_response, redirect, render_template, request, url_for

import CurrencyRouletteGame
import GuessGame
import MemoryGame
import Rounds
from Rounds import RoundStoreError
from Score import PLAYER_NAME_MAX_LENGTH, normalize_player_name
from Utils import parse_number_in_range

# Internal port of the web games (the score service uses 5000)
PORT = 5001

# Where the "See the score" link points
SCORE_URL = os.environ.get("WOG_SCORE_URL", "http://localhost:8777/")

# Exchange-rate API. Overridden only in tests, for example to simulate an API failure.
EXCHANGE_API_URL = os.environ.get("WOG_EXCHANGE_API_URL", CurrencyRouletteGame.API_URL)

# The three games, in the same order as the command-line menu
GAMES = {
    "memory": {"title": "Memory Game", "page": "memory_game",
               "description": "a sequence of numbers will appear for 0.7 seconds "
                              "and you have to guess it back"},
    "guess": {"title": "Guess Game", "page": "guess_game",
              "description": "guess a number and see if you chose like the computer"},
    "currency": {"title": "Currency Roulette", "page": "currency_game",
                 "description": "try and guess the value of a random amount of USD in ILS"},
}
DIFFICULTIES = list(range(Rounds.MIN_DIFFICULTY, Rounds.MAX_DIFFICULTY + 1))

app = Flask(__name__)


def new_secret(game, difficulty):
    # The answer is created and kept on the server, never sent to the browser.
    # Currency Roulette raises ExchangeRateError when the rate is not available.
    if game == "guess":
        return {"number": GuessGame.generate_number(difficulty)}
    if game == "memory":
        return {"sequence": MemoryGame.generate_sequence(difficulty)}
    if game == "currency":
        amount = CurrencyRouletteGame.generate_amount()
        rate = CurrencyRouletteGame.get_exchange_rate(EXCHANGE_API_URL)
        return {"amount": amount, "rate": rate,
                "correct": CurrencyRouletteGame.calculate_ils(amount, rate)}
    raise ValueError(f"unknown game: {game}")


def currency_margin(difficulty):
    # The allowed distance from the correct value, from the game's own rule
    lower, upper = CurrencyRouletteGame.get_money_interval(difficulty, Decimal(0))
    return upper


def result_details(game_round):
    # Shown only after the round is finished, so revealing the answer is safe
    secret, answer = game_round["secret"], game_round["answer"]
    if game_round["game"] == "guess":
        return [f"Your guess: {answer['guess']}.",
                f"The secret number was {secret['number']}."]
    if game_round["game"] == "memory":
        return ["Your answer: " + " ".join(str(n) for n in answer["numbers"]) + ".",
                "The sequence was: " + " ".join(str(n) for n in secret["sequence"]) + "."]
    if game_round["game"] == "currency":
        return [f"Your guess: {answer['guess']} ILS.",
                f"The correct value of {secret['amount']} USD was {secret['correct']} ILS "
                f"(rate: {secret['rate']}).",
                f"A win needed a guess within {currency_margin(game_round['difficulty'])} ILS of it."]
    return []


def load_round(round_id, game):
    # Unknown id, or the id of another game's round: 404, nothing about the round is shown
    game_round = Rounds.get_round(round_id)
    if game_round is None or game_round["game"] != game:
        abort(404)
    return game_round


def no_store(body, status=200):
    # The browser must not keep a copy: the Back button cannot bring the sequence back
    response = make_response(body, status)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(RoundStoreError)
def database_unavailable(error):
    # Details go to the server log; the player gets a clear message and nothing is recorded
    print(f"Error: {error}")
    return render_template("error.html",
                           message="Error: the game database is not available. "
                                   "Nothing was recorded - please try again later."), 503


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", message="This page or round does not exist."), 404


@app.get("/")
def intro():
    return render_template("intro.html", name_max=PLAYER_NAME_MAX_LENGTH)


@app.route("/gamepicker", methods=["GET", "POST"])
def game_picker():
    if request.method == "GET":
        name = normalize_player_name(request.args.get("name", ""))
        return render_template("gamepicker.html", name=name, games=GAMES,
                               difficulties=DIFFICULTIES)

    # Validate on the server, even though the form already limits the choices
    name = normalize_player_name(request.form.get("name", ""))
    game = request.form.get("game", "")
    errors = []
    if game not in GAMES:
        errors.append("Please choose one of the games.")
    try:
        difficulty = parse_number_in_range(request.form.get("difficulty", ""),
                                           Rounds.MIN_DIFFICULTY, Rounds.MAX_DIFFICULTY)
    except ValueError as error:
        errors.append(str(error))
    if errors:
        return render_template("gamepicker.html", name=name, games=GAMES,
                               difficulties=DIFFICULTIES, errors=errors, chosen_game=game), 400

    try:
        secret = new_secret(game, difficulty)
    except CurrencyRouletteGame.ExchangeRateError as error:
        # No round is created, so nothing can be scored by mistake
        print(f"Error: {error}")
        return render_template("error.html",
                               message=f"Error: {error}. The round was not started and "
                                       "no points were changed. Please try again later.",
                               retry_url=url_for("game_picker", name=name)), 503

    round_id = Rounds.create_round(game, difficulty, name, secret)
    # 303: the browser follows with a GET, so a refresh never posts the form again
    return redirect(url_for(GAMES[game]["page"], round_id=round_id), code=303)


@app.route("/guessgame/<round_id>", methods=["GET", "POST"])
def guess_game(round_id):
    game_round = load_round(round_id, "guess")
    # A finished round is never played again: show its saved result
    if game_round["status"] != "open":
        return redirect(url_for("result", round_id=round_id), code=303)
    difficulty = game_round["difficulty"]
    page = {"round_id": round_id, "difficulty": difficulty, "player": game_round["player_name"]}

    if request.method == "POST":
        text = request.form.get("guess", "")
        try:
            guess = parse_number_in_range(text, 1, difficulty)
        except ValueError as error:
            return render_template("guessgame.html", **page, error=str(error), value=text), 400
        # The server decides: the secret comes from the database, not from the browser
        won = GuessGame.compare_results(guess, game_round["secret"]["number"])
        Rounds.finish_round(round_id, won, {"guess": guess})
        return redirect(url_for("result", round_id=round_id), code=303)

    return render_template("guessgame.html", **page)


@app.route("/memorygame/<round_id>", methods=["GET", "POST"])
def memory_game(round_id):
    game_round = load_round(round_id, "memory")
    if game_round["status"] != "open":
        return redirect(url_for("result", round_id=round_id), code=303)
    difficulty = game_round["difficulty"]
    page = {"round_id": round_id, "difficulty": difficulty, "player": game_round["player_name"]}

    if request.method == "POST":
        text = request.form.get("numbers", "")
        try:
            numbers = MemoryGame.parse_numbers(text, difficulty)
        except ValueError as error:
            # The form again, never the sequence
            return no_store(render_template("memorygame.html", **page,
                                            error=f"Invalid input: {error}.", value=text), 400)
        # The server decides: the sequence comes from the database, not from the browser
        won = MemoryGame.is_list_equal(game_round["secret"]["sequence"], numbers)
        Rounds.finish_round(round_id, won, {"numbers": numbers})
        return redirect(url_for("result", round_id=round_id), code=303)

    # The sequence is sent only on the first view of the round; a refresh gets the form only
    if Rounds.mark_shown(round_id):
        return no_store(render_template("memorygame.html", **page,
                                        sequence=game_round["secret"]["sequence"]))
    return no_store(render_template("memorygame.html", **page,
                                    notice="The sequence of this round was already shown. "
                                           "Enter the numbers you remember."))


@app.route("/currencygame/<round_id>", methods=["GET", "POST"])
def currency_game(round_id):
    game_round = load_round(round_id, "currency")
    if game_round["status"] != "open":
        return redirect(url_for("result", round_id=round_id), code=303)
    difficulty = game_round["difficulty"]
    secret = game_round["secret"]
    # Only the USD amount is sent to the browser; the correct ILS value stays on the server
    page = {"round_id": round_id, "difficulty": difficulty, "player": game_round["player_name"],
            "amount": secret["amount"], "margin": currency_margin(difficulty)}

    if request.method == "POST":
        text = request.form.get("guess", "")
        try:
            guess = CurrencyRouletteGame.parse_guess(text)
        except ValueError as error:
            return render_template("currencygame.html", **page,
                                   error=f"Invalid input: {error}.", value=text), 400
        # The server decides, with the value stored when the round started
        interval = CurrencyRouletteGame.get_money_interval(difficulty, Decimal(secret["correct"]))
        won = CurrencyRouletteGame.is_guess_in_interval(guess, interval)
        Rounds.finish_round(round_id, won, {"guess": guess})
        return redirect(url_for("result", round_id=round_id), code=303)

    return render_template("currencygame.html", **page)


@app.get("/result/<round_id>")
def result(round_id):
    game_round = Rounds.get_round(round_id)
    if game_round is None or game_round["game"] not in GAMES:
        abort(404)
    # Not finished yet: back to its game page
    if game_round["status"] == "open":
        return redirect(url_for(GAMES[game_round["game"]]["page"], round_id=round_id), code=303)
    # Only reads the saved result: a refresh never adds points
    return render_template("result.html", game_round=game_round,
                           title=GAMES[game_round["game"]]["title"],
                           details=result_details(game_round), score_url=SCORE_URL)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=PORT)
