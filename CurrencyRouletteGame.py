import random
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import requests

API_URL = "https://open.er-api.com/v6/latest/USD"
CENTS = Decimal("0.01")


class ExchangeRateError(Exception):
    """The USD to ILS exchange rate could not be retrieved, or it was invalid."""


def generate_amount():
    return random.randint(1, 100)


def get_exchange_rate(url=API_URL):
    """Return the current USD to ILS rate as a Decimal.

    Raises ExchangeRateError on any failure. No printing here: the command line
    and the web page each show the error in their own way.
    """
    try:
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        rate = Decimal(str(response.json()["rates"]["ILS"]))
    except (requests.RequestException, ValueError, KeyError, TypeError, InvalidOperation) as error:
        raise ExchangeRateError("could not retrieve the USD to ILS exchange rate") from error
    if not rate.is_finite() or rate <= 0:
        raise ExchangeRateError("received an invalid exchange rate")
    return rate


def calculate_ils(amount, rate):
    return (Decimal(amount) * rate).quantize(CENTS, rounding=ROUND_HALF_UP)


def get_money_interval(difficulty, correct_amount):
    margin = Decimal(5 - difficulty)
    return correct_amount - margin, correct_amount + margin


def is_guess_in_interval(guess, interval):
    lower, upper = interval
    return lower <= guess <= upper


def parse_guess(text):
    """Turn the player's text into a Decimal rounded to cents.

    Raises ValueError with a message for the player. Shared by the command line
    and the web page, so both validate the guess in exactly the same way.
    """
    try:
        guess = Decimal(str(text).strip()).quantize(CENTS, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        raise ValueError("please enter a number, for example 36 or 36.50") from None
    if not guess.is_finite() or guess < 0:
        raise ValueError("please enter a non-negative number")
    return guess


def get_guess_from_user(amount):
    while True:
        try:
            return parse_guess(input(f"How much is {amount} USD in ILS? "))
        except ValueError as error:
            print(f"Invalid input: {error}.")


def play(difficulty):
    amount = generate_amount()
    try:
        rate = get_exchange_rate()
    except ExchangeRateError as error:
        print(f"Error: {error}. The round is cancelled.")
        return None
    correct_amount = calculate_ils(amount, rate)
    interval = get_money_interval(difficulty, correct_amount)
    guess = get_guess_from_user(amount)
    result = is_guess_in_interval(guess, interval)
    print(f"The correct value was {correct_amount} ILS (rate: {rate}).")
    return result
