"""Count the words of a text with Sudachi and the owner's dictionary (design 4.3)."""

# Building the user dictionary takes about three seconds, so one session shares the
# tokenizers and only the tests of the building itself build their own.

import tempfile
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import pytest
from sudachipy.sudachipy import Tokenizer

from tech_blog_wordcloud.spelling import Word, add_up
from tech_blog_wordcloud.tokenizer import UserDictionaryBuildError, open_tokenizer
from tech_blog_wordcloud.user_dictionary import DictionaryEntry
from tech_blog_wordcloud.word_counter import count_words
from tech_blog_wordcloud.word_rules import WordRules

NOUN = "名詞"
RULES = WordRules(frozenset({NOUN, "動詞", "形容詞", "形状詞"}), frozenset())
ENTRIES = (
    DictionaryEntry("架空雲海計画", "カクウウンカイケイカク", "架空雲海計画", "proper"),
    DictionaryEntry("朝霧手帳", "アサギリテチョウ", "朝霧,手帳", "proper"),
    DictionaryEntry("雲海図鑑", "ウンカイズカン", ' "引用"/斜線\\逆 ', "proper"),
    DictionaryEntry("Kumo Memo", "クモメモ", "Kumo Memo", "proper"),
    DictionaryEntry("庭園手帳", "テイエンテチョウ", "庭園ノート", "common"),
    DictionaryEntry("夕霧帳", "ユウギリチョウ", "夕霧\r\n帳", "proper"),
    DictionaryEntry("雨音帳", "アマオトチョウ", "\\u0041\\u0042", "proper"),
    DictionaryEntry("月影帳", "ツキカゲチョウ", "1.1.1.1", "proper"),
)


@pytest.fixture(scope="session")
def plain() -> Iterator[Tokenizer]:
    """Sudachi with its own dictionary only."""
    with open_tokenizer(()) as tokenizer:
        yield tokenizer


@pytest.fixture(scope="session")
def with_entries() -> Iterator[Tokenizer]:
    """Sudachi with the user dictionary of ENTRIES, built once."""
    with open_tokenizer(ENTRIES) as tokenizer:
        yield tokenizer


def _shown(tokenizer: Tokenizer, text: str, rules: WordRules) -> Counter[str]:
    """Count the words of a text the way a unit shows them."""
    return Counter(add_up(count_words(tokenizer, text, rules)))


# --- the words of a text


def test_inflections_and_spellings_are_counted_under_their_normalized_form(
    plain: Tokenizer,
) -> None:
    """走った and 走る are one word, and so are サーバ and サーバー."""
    text = "昨日は走った。今日も走る。\nサーバとサーバー"

    counts = _shown(plain, text, RULES)

    assert counts == Counter({"走る": 2, "サーバー": 2, "昨日": 1, "今日": 1})


def test_an_auxiliary_verb_counts_only_when_the_settings_include_it(
    plain: Tokenizer,
) -> None:
    """ます and です are longer than one hiragana, so only their kind drops them."""
    text = "猫が走ります。猫です。"
    with_auxiliaries = WordRules(RULES.included_pos | {"助動詞"}, frozenset())

    assert _shown(plain, text, RULES) == Counter({"猫": 2, "走る": 1})
    assert _shown(plain, text, with_auxiliaries) == Counter(
        {"猫": 2, "走る": 1, "ます": 1, "です": 1}
    )


def test_every_line_of_the_text_is_counted(plain: Tokenizer) -> None:
    """Empty lines add nothing, and no text at all is no word."""
    assert _shown(plain, "猫\n\n猫\n", RULES) == Counter({"猫": 2})
    assert _shown(plain, "", RULES) == Counter()


def test_a_line_longer_than_sudachi_takes_is_counted_in_pieces(
    plain: Tokenizer,
) -> None:
    """Cut after sentences, the pieces give the same counts as the whole would."""
    sentence = "猫が走る。"
    repeats = 5000
    assert len(sentence.encode()) * repeats > 49_149

    counts = _shown(plain, sentence * repeats, RULES)

    assert counts == Counter({"猫": repeats, "走る": repeats})


def test_the_rules_of_the_settings_apply(plain: Tokenizer) -> None:
    """Parts of speech, excluded forms and the shape of a word, all of them."""
    rules = WordRules(frozenset({NOUN}), frozenset({"雲海"}))

    counts = _shown(plain, "猫が雲海を走った。3 と★", rules)

    assert counts == Counter({"猫": 1})


# --- the spelling of a word


@pytest.mark.parametrize(
    ("text", "words"),
    [
        pytest.param("した", [("為る", "する")], id="inflected"),
        pytest.param(
            "できた。出来た。",
            [("出来る", "できる"), ("出来る", "出来る")],
            id="two-spellings",
        ),
        pytest.param(
            "感じた。感じる。",
            [("感じる", "感じる"), ("感じる", "感じる")],
            id="zuru-is-the-old-form-of-jiru",
        ),
        pytest.param("Playwright", [("playwright", "Playwright")], id="case"),
        pytest.param("Web", [("ウェブ", "Web")], id="case-and-another-script"),
        pytest.param("The", [("ザ", "The")], id="a-form-in-upper-case"),
        pytest.param("\uff2b\uff35\uff2d\uff2f", [("kumo", "KUMO")], id="full-width"),
        pytest.param("ﾃｽﾄ", [("テスト", "テスト")], id="half-width"),
    ],
)
def test_a_word_keeps_the_spelling_of_the_article(
    plain: Tokenizer, text: str, words: list[tuple[str, str]]
) -> None:
    """Only the inflection and the width of the characters go."""
    counts = count_words(plain, text, RULES)

    assert counts == Counter([Word(*word) for word in words])


def test_a_sign_that_stands_for_a_word_is_shown_as_the_word(
    plain: Tokenizer,
) -> None:
    """The sign itself is not one of the words that are counted."""
    assert count_words(plain, "‰", RULES) == Counter({Word("パーミル", "パーミル"): 1})


@pytest.mark.parametrize("excluded", ["する", "為る"])
def test_a_word_is_excluded_by_its_spelling_and_by_its_normalized_form(
    plain: Tokenizer, excluded: str
) -> None:
    """The owner can register the word as the page shows it."""
    rules = WordRules(RULES.included_pos, frozenset({excluded}))

    assert _shown(plain, "確認した。", rules) == Counter({"確認": 1})


def test_an_inflection_excludes_nothing(plain: Tokenizer) -> None:
    """It is neither the spelling nor the normalized form."""
    rules = WordRules(RULES.included_pos, frozenset({"した", "し"}))

    assert _shown(plain, "確認した。", rules) == Counter({"確認": 1, "する": 1})


# --- the owner's words


@pytest.mark.parametrize(
    ("sentence", "registered"),
    [
        pytest.param("猫が架空雲海計画を眺める。", "架空雲海計画", id="plain"),
        pytest.param("猫が朝霧手帳を眺める。", "朝霧,手帳", id="comma"),
        pytest.param(
            "猫が雲海図鑑を眺める。", ' "引用"/斜線\\逆 ', id="quotes-and-spaces"
        ),
        pytest.param(
            "猫がＫＵＭＯ ＭＥＭＯを眺める。", "Kumo Memo", id="case-and-width"
        ),
        pytest.param("猫が庭園手帳を眺める。", "庭園ノート", id="another-form"),
        pytest.param("猫が夕霧帳を眺める。", "夕霧\r\n帳", id="line-break"),
        pytest.param("猫が雨音帳を眺める。", "\\u0041\\u0042", id="like-an-escape"),
    ],
)
def test_a_registered_word_is_counted_whole_under_its_registered_form(
    with_entries: Tokenizer, sentence: str, registered: str
) -> None:
    """Whatever characters the form has, the form itself is what is counted."""
    counts = count_words(with_entries, sentence, RULES)

    words = ("猫", registered, "眺める")
    assert counts == Counter(Word(word, word) for word in words)


def test_the_same_text_is_split_without_the_registered_word(plain: Tokenizer) -> None:
    """So it is the user dictionary that keeps it whole above."""
    counts = _shown(plain, "猫がＫＵＭＯ ＭＥＭＯを眺める。", RULES)

    assert counts == Counter({"猫": 1, "KUMO": 1, "MEMO": 1, "眺める": 1})


def test_a_registered_form_without_a_letter_is_not_counted(
    with_entries: Tokenizer,
) -> None:
    """The shape of a word is judged for the owner's words like for any other."""
    counts = _shown(with_entries, "猫が月影帳を眺める。", RULES)

    assert counts == Counter({"猫": 1, "眺める": 1})


def test_a_registered_word_is_a_noun_for_the_parts_of_speech(
    with_entries: Tokenizer,
) -> None:
    """Without nouns in the settings it is not counted."""
    rules = WordRules(frozenset({"動詞"}), frozenset())

    counts = _shown(with_entries, "猫が朝霧手帳を眺める。", rules)

    assert counts == Counter({"眺める": 1})


def test_a_registered_form_is_excluded_by_the_form_and_not_by_the_surface(
    with_entries: Tokenizer,
) -> None:
    """The excluded words are normalized forms, as written in the dictionary."""
    by_form = WordRules(frozenset({NOUN}), frozenset({"朝霧,手帳"}))
    by_surface = WordRules(frozenset({NOUN}), frozenset({"朝霧手帳"}))
    sentence = "朝霧手帳"

    assert _shown(with_entries, sentence, by_form) == Counter()
    assert _shown(with_entries, sentence, by_surface) == Counter({"朝霧,手帳": 1})


def test_the_words_of_sudachi_are_unchanged_by_the_user_dictionary(
    with_entries: Tokenizer, plain: Tokenizer
) -> None:
    """A text without the owner's words is counted the same."""
    text = "昨日は走った。猫が庭を眺める。"

    assert _shown(with_entries, text, RULES) == _shown(plain, text, RULES)


# --- building the dictionary


def test_a_dictionary_that_cannot_be_built_fails_without_quoting_its_words(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """The builder's own output holds the words, so only its exit code is reported."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    broken = DictionaryEntry("", "ヒミツノヨミ", "秘密の語", "proper")

    with pytest.raises(UserDictionaryBuildError) as error, open_tokenizer([broken]):
        pytest.fail("no tokenizer should be made")

    assert str(error.value) == "the user dictionary could not be built (exit code 1)"
    assert error.value.__cause__ is None
    streams = capfd.readouterr()
    assert (streams.out, streams.err) == ("", "")
    assert list(tmp_path.iterdir()) == []


def test_the_files_of_the_build_are_removed_when_the_tokenizer_is_closed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Neither the CSV nor the built dictionary stays behind."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))

    with open_tokenizer(ENTRIES[:1]) as tokenizer:
        assert _shown(tokenizer, "架空雲海計画", RULES) == Counter({"架空雲海計画": 1})
        assert list(tmp_path.iterdir()) != []

    assert list(tmp_path.iterdir()) == []
