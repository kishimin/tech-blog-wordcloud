"""Split a long line so that Sudachi can take it (docs/design.md 4.3)."""

from collections.abc import Callable

# The most bytes of UTF-8 that Sudachi accepts in one text. It fails on more.
MAX_BYTES = 49_149

_SENTENCE_ENDS = frozenset("。！？!?")
_PAUSES = frozenset("、，")


def split_line(line: str) -> list[str]:
    """Return the line in pieces that fit, cut where a word is least likely to be."""
    pieces: list[str] = []
    rest = line
    while len(rest.encode("utf-8")) > MAX_BYTES:
        # A piece of bytes that ends inside a character leaves that character out.
        window = rest.encode("utf-8")[:MAX_BYTES].decode("utf-8", errors="ignore")
        cut = _cut_after(window)
        pieces.append(rest[:cut])
        rest = rest[cut:]
    pieces.append(rest)
    return pieces


def _is_sentence_end(character: str) -> bool:
    return character in _SENTENCE_ENDS


def _is_pause(character: str) -> bool:
    return character.isspace() or character in _PAUSES


def _cut_after(window: str) -> int:
    """Return how many characters of the window the first piece takes.

    The kind of place is chosen before its position: a piece that ends a sentence is
    better than a longer one that ends a clause. A dot is no place, since it also
    stands inside a number.
    """
    kinds: tuple[Callable[[str], bool], ...] = (_is_sentence_end, _is_pause)
    for is_place in kinds:
        for index in range(len(window) - 1, -1, -1):
            if is_place(window[index]):
                return index + 1
    return len(window)
