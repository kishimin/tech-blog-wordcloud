"""Which of the morphemes of an article are words that are counted (design 4.3)."""

import pytest

from tech_blog_wordcloud.word_rules import WordRules

NOUN = "名詞"
VERB = "動詞"


def _rules(
    included: tuple[str, ...] = (NOUN, VERB), excluded: tuple[str, ...] = ()
) -> WordRules:
    return WordRules(frozenset(included), frozenset(excluded))


# --- the part of speech


def test_a_word_is_counted_when_its_part_of_speech_is_included() -> None:
    """The major part of speech is what the settings list."""
    assert _rules().accepts(NOUN, "猫")
    assert _rules().accepts(VERB, "走る")


def test_a_word_is_not_counted_when_its_part_of_speech_is_not_included() -> None:
    """Whatever else is true of the word."""
    assert not _rules(included=(VERB,)).accepts(NOUN, "猫")
    assert not _rules(included=()).accepts(NOUN, "猫")


# --- the excluded words


def test_an_excluded_word_is_not_counted() -> None:
    """It is the normalized form that is compared, as a whole."""
    rules = _rules(excluded=("走る",))

    assert not rules.accepts(VERB, "走る")
    assert rules.accepts(VERB, "走")
    assert rules.accepts(VERB, "走る人")
    assert rules.accepts(VERB, "走った")


def test_an_excluded_word_is_compared_as_it_is_written_in_the_settings() -> None:
    """The settings side is not converted: another case or width is another word."""
    rules = _rules(excluded=("Kumo", "\uff4b\uff55\uff4d\uff4f"))

    assert rules.accepts(NOUN, "kumo")
    assert rules.accepts(NOUN, "KUMO")
    assert not rules.accepts(NOUN, "Kumo")


def test_nothing_is_excluded_without_excluded_words() -> None:
    """An empty list of excluded words leaves every word to the other rules."""
    assert _rules(excluded=()).accepts(NOUN, "猫")


# --- what a word is made of


@pytest.mark.parametrize(
    "form",
    [
        pytest.param("猫", id="one-kanji"),
        pytest.param("から", id="two-hiragana"),
        pytest.param("ア", id="one-katakana"),
        pytest.param("a", id="one-latin-letter"),
        pytest.param("サーバー", id="long-sound-mark-inside"),
        pytest.param("人々", id="repeat-mark-inside"),
        pytest.param("x86", id="digits-with-a-letter"),
        pytest.param("C++", id="symbols-with-a-letter"),
        pytest.param("kumo memo", id="space-inside"),
        pytest.param("\U00020bb7", id="a-letter-outside-the-bmp"),
        pytest.param("\u01c5", id="a-titlecase-letter"),
    ],
)
def test_a_word_with_a_letter_is_counted(form: str) -> None:
    """A letter is a character of Unicode category L, the modifiers excepted."""
    assert _rules().accepts(NOUN, form)


@pytest.mark.parametrize(
    "form",
    [
        pytest.param("", id="nothing"),
        pytest.param(" ", id="space"),
        pytest.param("\u3000\t\n", id="spaces-of-other-kinds"),
        pytest.param("。", id="full-stop"),
        pytest.param("!?", id="marks"),
        pytest.param("★", id="symbol"),
        pytest.param("😀", id="emoji"),
        pytest.param("3", id="digit"),
        pytest.param("1.2", id="decimal"),
        pytest.param("12:30", id="time"),
        pytest.param("\uff11\uff12", id="full-width-digits"),
        pytest.param("ー", id="long-sound-mark"),
        pytest.param("々", id="repeat-mark"),
        pytest.param("ーー々", id="marks-that-only-repeat-or-lengthen"),
    ],
)
def test_a_word_without_a_letter_is_not_counted(form: str) -> None:
    """Spaces, symbols and numbers go, in any combination."""
    assert not _rules().accepts(NOUN, form)


def test_a_word_of_a_letter_between_marks_is_counted() -> None:
    """The brackets of ㈱ do not make it a symbol: it holds a kanji."""
    assert _rules().accepts(NOUN, "( 株 )")


@pytest.mark.parametrize("form", ["あ", "ぁ", "ん", "ゔ", "\u3096"])
def test_a_single_hiragana_is_not_counted(form: str) -> None:
    """They are particles and endings that say nothing on their own."""
    assert not _rules().accepts(NOUN, form)


@pytest.mark.parametrize("form", ["ああ", "ア", "亜", "あー"])
def test_hiragana_in_company_or_of_another_kind_is_counted(form: str) -> None:
    """Only one hiragana character is dropped."""
    assert _rules().accepts(NOUN, form)


def test_the_form_is_judged_after_the_part_of_speech_and_the_exclusion() -> None:
    """A word that fails any one of the three is not counted."""
    rules = _rules(included=(NOUN,), excluded=("猫",))

    assert not rules.accepts(VERB, "走る")
    assert not rules.accepts(NOUN, "猫")
    assert not rules.accepts(NOUN, "3")
    assert rules.accepts(NOUN, "庭")
