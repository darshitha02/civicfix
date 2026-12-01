import re
from difflib import SequenceMatcher


def _words(value: str) -> set[str]:
    return set(re.sub(r"[^a-z0-9 ]", " ", value.lower()).split())


def similarity(left: str, right: str) -> float:
    left_text = " ".join(_words(left))
    right_text = " ".join(_words(right))
    left_words, right_words = set(left_text.split()), set(right_text.split())
    overlap = len(left_words & right_words) / max(1, len(left_words | right_words))
    return max(SequenceMatcher(None, left_text, right_text).ratio(), overlap)


def token_similarity(left: str, right: str) -> float:
    left_words, right_words = _words(left), _words(right)
    return len(left_words & right_words) / max(1, len(left_words | right_words))
