"""Decide which morphemes are counted as words (docs/design.md 4.3)."""

import unicodedata
from dataclasses import dataclass

# The hiragana letters, from small A to VU. The marks that follow them are not letters.
_FIRST_HIRAGANA = 0x3041
_LAST_HIRAGANA = 0x3096
# The categories of letters that carry a meaning of their own. Lm holds the marks that
# repeat or lengthen a letter (ー, 々), which are no word without one before them.
_LETTERS = frozenset({"Lu", "Ll", "Lt", "Lo"})


@dataclass(frozen=True)
class WordRules:
    """The settings that decide what a word is."""

    included_pos: frozenset[str]
    excluded_words: frozenset[str]

    def accepts(self, pos: str, normalized_form: str) -> bool:
        """Tell whether a morpheme is counted, by its major part of speech and form."""
        return (
            pos in self.included_pos
            and not self.excludes(normalized_form)
            and has_the_shape_of_a_word(normalized_form)
        )

    def excludes(self, text: str) -> bool:
        """Tell whether the settings list a text, as a whole and as it is written."""
        return text in self.excluded_words


def has_the_shape_of_a_word(text: str) -> bool:
    """Tell whether a text is more than symbols, numbers or a single hiragana."""
    return _has_letter(text) and not _is_one_hiragana(text)


def _has_letter(text: str) -> bool:
    return any(unicodedata.category(character) in _LETTERS for character in text)


def _is_one_hiragana(text: str) -> bool:
    return len(text) == 1 and _FIRST_HIRAGANA <= ord(text) <= _LAST_HIRAGANA
