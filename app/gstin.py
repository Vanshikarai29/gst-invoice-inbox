"""GSTIN format and check-digit rules."""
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
