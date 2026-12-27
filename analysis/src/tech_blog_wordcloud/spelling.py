"""Choose the spelling each word of a unit is shown with (docs/design.md 4.4)."""

from collections import defaultdict
from collections.abc import Mapping
from typing import NamedTuple


class Word(NamedTuple):
    """A counted word: the form it is added up under, and how an article writes it."""

    form: str
    spelling: str


def add_up(words: Mapping[Word, int]) -> dict[str, int]:
    """Return how often each word appears, under the spelling it is shown with.

    No two words get the same spelling. A normalized form belongs to its own word
    alone, so it is always free to fall back on.
    """
    spellings: defaultdict[str, dict[str, int]] = defaultdict(dict)
    for word, frequency in words.items():
        spellings[word.form][word.spelling] = frequency
    totals = {form: sum(used.values()) for form, used in spellings.items()}
    shown: dict[str, int] = {}
    # The more frequent word is the first to choose, so the order the words came in
    # does not matter.
    for form in sorted(totals, key=lambda form: (-totals[form], form)):
        spelling = _most_used(form, spellings[form])
        if spelling in totals or spelling in shown:
            spelling = form
        shown[spelling] = totals[form]
    return shown


def _most_used(form: str, used: Mapping[str, int]) -> str:
    """Return the most used spelling, or among equal ones the form, then code points."""
    return min(used, key=lambda spelling: (-used[spelling], spelling != form, spelling))
