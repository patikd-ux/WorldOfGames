import random
import time

from Utils import Screen_cleaner


def generate_sequence(difficulty):
    return [random.randint(1, 101) for _ in range(difficulty)]


def display_sequence(sequence):
    print("Remember this sequence: " + " ".join(str(n) for n in sequence), flush=True)
    time.sleep(0.7)
    Screen_cleaner()


def parse_numbers(text, difficulty):
    """Turn the player's text into a list of exactly `difficulty` whole numbers.

    Raises ValueError with a message for the player. Shared by the command line
    and the web page, so both validate the answer in exactly the same way.
    """
    parts = str(text).split()
    if len(parts) != difficulty:
        raise ValueError(f"please enter exactly {difficulty} numbers")
    try:
        return [int(part) for part in parts]
    except ValueError:
        raise ValueError("please enter whole numbers only, separated by spaces") from None


def get_list_from_user(difficulty):
    while True:
        user_input = input(f"Enter the {difficulty} numbers you saw, separated by spaces: ")
        try:
            return parse_numbers(user_input, difficulty)
        except ValueError as error:
            print(f"Invalid input: {error}.")


def is_list_equal(list_a, list_b):
    return list_a == list_b


def play(difficulty):
    sequence = generate_sequence(difficulty)
    display_sequence(sequence)
    user_list = get_list_from_user(difficulty)
    result = is_list_equal(sequence, user_list)
    print("The sequence was: " + " ".join(str(n) for n in sequence))
    return result
