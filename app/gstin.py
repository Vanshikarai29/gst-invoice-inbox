"""GSTIN format and check-digit rules."""
import itertools
import re

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
PATTERN = re.compile(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]")


def check_digit(first14: str) -> str:
    total = 0
    for position, char in enumerate(first14):
        product = ALPHABET.index(char) * (1 if position % 2 == 0 else 2)
        total += product // 36 + product % 36
    return ALPHABET[(36 - total % 36) % 36]


def is_valid(gstin: str) -> bool:
    return bool(PATTERN.fullmatch(gstin)) and check_digit(gstin[:14]) == gstin[14]


# Characters an OCR engine mistakes for each other, and which kinds of position accept them.
LOOKALIKES = {"0": "OQD", "O": "0", "Q": "0", "D": "0", "1": "IL", "I": "1L", "L": "1I", "!": "1I", "|": "1I",
              "2": "Z", "Z": "2", "5": "S", "S": "5", "8": "B", "B": "8"}


def _allowed(position: int, char: str) -> bool:
    if position in (0, 1, 7, 8, 9, 10):
        return char.isdigit()
    if position in (2, 3, 4, 5, 6, 11):
        return char.isalpha()
    if position == 13:
        return char == "Z"
    return char.isalnum()


def repair(text: str) -> str:
    """Fix look-alike characters in a GSTIN read by OCR.

    Only used on OCR text. A fix is accepted only when it turns an invalid GSTIN into exactly
    one valid one, so the check digit confirms it. Anything else is returned unchanged for a person.
    """
    candidate = re.sub(r"\s+", "", text.upper())
    if len(candidate) != 15:
        return text
    if is_valid(candidate):
        return candidate
    options = [[c for c in dict.fromkeys(candidate[i] + LOOKALIKES.get(candidate[i], "")) if _allowed(i, c)]
               for i in range(15)]
    total = 1
    for choices in options:
        total *= max(len(choices), 1)
    if total > 512 or not all(options):
        return text
    found = [value for value in map("".join, itertools.product(*options)) if is_valid(value)]
    return found[0] if len(found) == 1 else text
