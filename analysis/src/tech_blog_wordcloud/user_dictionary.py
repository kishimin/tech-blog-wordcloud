"""The words the owner registered for Sudachi (docs/design.md 4.3)."""

import csv
import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

type PosKind = Literal["proper", "common"]

# The columns of the V1 form of Sudachi's user dictionary, and UserData after them.
HEADER = (
    "IndexForm",
    "LeftId",
    "RightId",
    "Cost",
    "Headword",
    "POS1",
    "POS2",
    "POS3",
    "POS4",
    "POS5",
    "POS6",
    "ReadingForm",
    "NormalizedForm",
    "DictionaryForm",
    "SplitA",
    "SplitB",
    "WordStructure",
    "UserData",
)

# The connection id and the second part of speech of each kind, which are those of
# the proper and the common nouns of SudachiDict.
_PROPER = ("4786", "固有名詞")
_COMMON = ("5146", "普通名詞")
# Asks Sudachi to estimate the cost of the word.
_ESTIMATED_COST = "-32768"


@dataclass(frozen=True)
class DictionaryEntry:
    """A word of the user dictionary as the admin site stores it."""

    surface: str
    reading: str
    normalized_form: str
    pos: PosKind


def dictionary_csv(
    entries: Sequence[DictionaryEntry], normalize: Callable[[str], str]
) -> str:
    r"""Return the CSV of the entries, in the order they are given.

    The index form is the surface as Sudachi normalizes a text before it looks a word
    up. The registered normalized form goes into the user data, never into the
    NormalizedForm column: that column reads a comma as the start of a reference to
    another word. Backslashes are escaped, because Sudachi reads \uXXXX in any column
    as the character it names.
    """
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows(_row_of(entry, normalize) for entry in entries)
    return buffer.getvalue()


def _escaped(text: str) -> str:
    return text.replace("\\", r"\u005c")


def _row_of(entry: DictionaryEntry, normalize: Callable[[str], str]) -> list[str]:
    connection_id, detail = _PROPER if entry.pos == "proper" else _COMMON
    return [
        _escaped(normalize(entry.surface)),
        connection_id,
        connection_id,
        _ESTIMATED_COST,
        _escaped(entry.surface),
        "名詞",
        detail,
        "一般",
        "*",
        "*",
        "*",
        _escaped(entry.reading),
        "",
        "",
        "",
        "",
        "",
        _escaped(entry.normalized_form),
    ]
