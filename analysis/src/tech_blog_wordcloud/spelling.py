"""Choose the spelling each word of a unit is shown with (docs/design.md 4.4)."""

from collections import Counter, defaultdict
from collections.abc import Mapping
from typing import NamedTuple


class Word(NamedTuple):
    """A counted word: the form it is added up under, and how an article writes it."""

    form: str
    spelling: str


def add_up(words: Mapping[Word, int]) -> Counter[str]:
    """Return how often each word appears, under the spelling it is shown with.

    Words that end up with the same spelling are one entry. Showing one of them under
    its normalized form instead would keep them apart, but a single いらない in the
    articles would then turn hundreds of いる into 居る, which nobody wrote.
    """
    spellings: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for word, frequency in words.items():
        spellings[word.form][word.spelling] += frequency
    shown: Counter[str] = Counter()
    for form, used in spellings.items():
        shown[_most_used(form, used)] += used.total()
    return shown


def _most_used(form: str, used: Mapping[str, int]) -> str:
    """Return the most used spelling, or among equal ones the form, then code points."""
    return min(used, key=lambda spelling: (-used[spelling], spelling != form, spelling))
