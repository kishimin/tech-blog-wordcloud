"""The words the owner registered for Sudachi (docs/design.md 4.3)."""

from dataclasses import dataclass
from typing import Literal


type PosKind = Literal["proper", "common"]


@dataclass(frozen=True)
class DictionaryEntry:
    """A word of the user dictionary as the admin site stores it."""

    surface: str
    reading: str
    normalized_form: str
    pos: PosKind
