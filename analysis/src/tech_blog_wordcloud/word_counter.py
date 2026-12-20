"""Count the words of a text (docs/design.md 4.3)."""

from collections import Counter

from sudachipy.sudachipy import Morpheme, SplitMode, Tokenizer

from tech_blog_wordcloud.line_split import split_line
from tech_blog_wordcloud.word_rules import WordRules

# The id of the first user dictionary among the dictionaries Sudachi has loaded.
_USER_DICTIONARY_ID = 1


def count_words(tokenizer: Tokenizer, text: str, rules: WordRules) -> Counter[str]:
    """Return how often each word appears, line by line, under its normalized form."""
    counts: Counter[str] = Counter()
    for line in text.splitlines():
        if not line:
            continue
        for piece in split_line(line):
            for morpheme in tokenizer.tokenize(piece, SplitMode.C):
                form = _form_of(morpheme)
                if rules.accepts(morpheme.part_of_speech()[0], form):
                    counts[form] += 1
    return counts


def _form_of(morpheme: Morpheme) -> str:
    """Return the form that is counted.

    A word of the user dictionary carries the registered form in its user data, since
    the normalized form column could not hold a comma.
    """
    if morpheme.dictionary_id() == _USER_DICTIONARY_ID:
        return morpheme.user_data()
    return morpheme.normalized_form()
