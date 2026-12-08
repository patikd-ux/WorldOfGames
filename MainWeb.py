import os

from flask import Flask, abort, redirect, render_template, request, url_for

import GuessGame
import Rounds
from Rounds import RoundStoreError
from Score import PLAYER_NAME_MAX_LENGTH, normalize_player_name
from Utils import parse_number_in_range

# Internal port of the web games (the score service uses 5000)
PORT = 5001

# Where the "See the score" link points
SCORE_URL = os.environ.get("WOG_SCORE_URL", "http://localhost:8777/")

# Games that have a web page. Memory and Currency are added in the next steps.
GAMES = {
    "guess": {"title": "Guess Game", "page": "guess_game",
              "description": "guess a number and see if you chose like the computer"},
}
DIFFICULTIES = list(range(Rounds.MIN_DIFFICULTY, Rounds.MAX_DIFFICULTY + 1))

app = Flask(__name__)


def new_secret(game, difficulty):
    # The answer is created and kept on the server, never sent to the browser
    if game == "guess":
        return {"number": GuessGame.generate_number(difficulty)}
    raise ValueError(f"unknown game: {game}")


def result_details(game_round):
    # Shown only after the round is finished, so revealing the answer is safe
    secret, answer = game_round["secret"], game_round["answer"]
    if game_round["game"] == "guess":
        return [f"Your guess: {answer['guess']}.",
                f"The secret number was {secret['number']}."]
    return []


def load_round(round_id, game):
    # Unknown id, or the id of another game's round: 404, nothing about the round is shown
    game_round = Rounds.get_round(round_id)
    if game_round is None or game_round["game"] != game:
        abort(404)
    return game_round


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

    round_id = Rounds.create_round(game, difficulty, name, new_secret(game, difficulty))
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
