"""Which spelling a word is shown with (docs/design.md 4.4)."""

from itertools import permutations

import pytest

from tech_blog_wordcloud.spelling import Word, add_up

DO = "為る"
CAN = "出来る"


def test_no_words_add_up_to_nothing() -> None:
    """An article may have no word at all."""
    assert add_up({}) == {}


def test_a_word_is_shown_in_the_spelling_of_the_articles() -> None:
    """Its normalized form is one that nobody wrote."""
    assert add_up({Word(DO, "する"): 3}) == {"する": 3}


@pytest.mark.parametrize(
    ("kana", "kanji", "expected"),
    [
        pytest.param(2, 1, "できる", id="kana"),
        pytest.param(1, 2, CAN, id="kanji"),
        pytest.param(2, 2, CAN, id="the-normalized-form-of-equal-ones"),
    ],
)
def test_the_most_used_spelling_stands_for_all(
    kana: int, kanji: int, expected: str
) -> None:
    """The frequency is that of every spelling together."""
    words = {Word(CAN, "できる"): kana, Word(CAN, CAN): kanji}

    assert add_up(words) == {expected: kana + kanji}


def test_equal_spellings_without_the_normalized_form_go_by_code_point() -> None:
    """T comes before t."""
    words = {
        Word("typescript", "Typescript"): 1,
        Word("typescript", "TypeScript"): 1,
    }

    assert add_up(words) == {"TypeScript": 2}


# --- words that look the same


def test_words_that_look_the_same_are_shown_once_with_their_frequencies_together() -> (
    None
):
    """A reader cannot tell 居る from 要る when both are written いる."""
    words = {Word("要る", "いる"): 1, Word("居る", "いる"): 2}

    assert add_up(words) == {"いる": 3}


def test_a_word_joins_the_one_whose_normalized_form_is_its_spelling() -> None:
    """The rare word does not push the frequent one back to a form nobody wrote."""
    assert add_up({Word(DO, "する"): 5, Word("する", "する"): 1}) == {"する": 6}


def test_a_spelling_that_did_not_win_does_not_join_words() -> None:
    """Only what is shown counts: 居る stands for its いる here."""
    words = {
        Word("居る", "居る"): 2,
        Word("居る", "いる"): 1,
        Word("要る", "いる"): 1,
    }

    assert add_up(words) == {"居る": 3, "いる": 1}


def test_the_order_of_the_words_changes_nothing() -> None:
    """The articles come in any order."""
    words = {
        Word("要る", "いる"): 2,
        Word("居る", "いる"): 2,
        Word(CAN, "できる"): 1,
        Word(CAN, CAN): 1,
    }

    results = [add_up(dict(order)) for order in permutations(words.items())]

    assert results == [{"いる": 4, CAN: 2}] * len(results)
