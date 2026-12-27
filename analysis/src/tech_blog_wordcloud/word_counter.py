"""Count the words of a text (docs/design.md 4.3)."""

import unicodedata
from collections import Counter

from sudachipy.sudachipy import Morpheme, SplitMode, Tokenizer

from tech_blog_wordcloud.line_split import split_line
from tech_blog_wordcloud.spelling import Word
from tech_blog_wordcloud.word_rules import WordRules, has_the_shape_of_a_word

# The id of the first user dictionary among the dictionaries Sudachi has loaded.
_USER_DICTIONARY_ID = 1


def count_words(tokenizer: Tokenizer, text: str, rules: WordRules) -> Counter[Word]:
    """Return how often each word appears in each of its spellings, line by line."""
    counts: Counter[Word] = Counter()
    for line in text.splitlines():
        if not line:
            continue
        for piece in split_line(line):
            for morpheme in tokenizer.tokenize(piece, SplitMode.C):
                word = _word_of(morpheme)
                pos = morpheme.part_of_speech()[0]
                # The pages show the spelling, so the owner excludes a word by it too.
                if rules.accepts(pos, word.form) and not rules.excludes(word.spelling):
                    counts[word] += 1
    return counts


def _word_of(morpheme: Morpheme) -> Word:
    """Return the form that is counted and the spelling of the article.

    A word of the user dictionary carries the registered form in its user data, since
    the normalized form column could not hold a comma. It is shown as registered.
    """
    if morpheme.dictionary_id() == _USER_DICTIONARY_ID:
        registered = morpheme.user_data()
        return Word(registered, registered)
    form = morpheme.normalized_form()
    spelling = _spelling_of(morpheme, form)
    # ‰ is counted as パーミル. The sign alone would not be a word, so it is not shown.
    return Word(form, spelling if has_the_shape_of_a_word(spelling) else form)


def _spelling_of(morpheme: Morpheme, form: str) -> str:
    """Return how the article writes a morpheme, without its inflection.

    Sudachi changes the case of letters in the dictionary form (The to THE), so a
    word that differs from it in nothing else is taken as it was written. It also
    takes 感じた for the old 感ずる, whose normalized form is the 感じる of today.
    """
    surface = unicodedata.normalize("NFKC", morpheme.surface())
    uninflected = unicodedata.normalize("NFKC", morpheme.dictionary_form())
    if surface.casefold() == uninflected.casefold():
        return surface
    stem = uninflected.removesuffix("ずる")
    return form if form == f"{stem}じる" else uninflected
