import os

# Returned when reading or writing the score fails.
# A valid score is always a whole number >= 0, so -1 can never be mistaken for one.
# (Part 3: the score and the leaderboard live in MySQL - see Database.py and Score.py.)
BAD_RETURN_CODE = -1


def Screen_cleaner():
    if os.name == "nt":
        os.system("")
    print("\033[H\033[2J\033[3J", end="", flush=True)


def parse_number_in_range(text, min_value, max_value):
    """Turn text into a whole number from min_value to max_value (inclusive).

    Raises ValueError with a message for the player. Shared by the command line
    and the web pages, so both validate in exactly the same way.
    """
    try:
        number = int(str(text).strip())
    except ValueError:
        raise ValueError("Invalid input: please enter a whole number "
                         f"between {min_value} and {max_value}.") from None
    if not min_value <= number <= max_value:
        raise ValueError(f"Out of range: please enter a number between {min_value} and {max_value}.")
    return number


def get_number_in_range(prompt, min_value, max_value):
    # Ask until the user enters a whole number from min_value to max_value (inclusive).
    while True:
        try:
            return parse_number_in_range(input(prompt), min_value, max_value)
        except ValueError as error:
            print(error)
