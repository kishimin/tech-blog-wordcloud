"""Acceptance test for Issue #5: counting the words and registering the results."""

# What is observed
# ----------------
# The entry point docs/design.md 4.6 defines and nothing behind it: the exit code of
# `tech_blog_wordcloud.analyze.analyze`, the body the Worker receives on
# `PUT /api/internal/results`, and what is written to the standard streams. Qiita, Zenn,
# the Worker and the token issuer are replaced at the httpx transport
# (analysis_stub.py), which also refuses every body that breaks docs/api-design.md.
# Sudachi and its dictionary are the real ones. The command itself is run as a process
# of its own, against a server on this machine.
#
# Each test is named after the criterion it proves, ac1 to ac11 in the order of the
# issue. `design` marks what docs/design.md 4.6 adds to them.
#
# The words and frequencies are written down by hand from the sentences next to them.
# Every test that expects something to be missing also expects the rest to be there,
# so a program that registers nothing cannot pass it.
#
# Why the entry point is imported inside the tests
# ------------------------------------------------
# One failing import at the top would stop the collection and hide which criteria are
# unmet.
#
# Why this is Medium
# ------------------
# docs/design.md 7.3 puts tests against Sudachi's dictionary and a stubbed HTTP service
# there.

# pyright: strict

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from importlib import import_module
from itertools import product
from typing import TYPE_CHECKING

import httpx
import pytest

from acceptance.analysis_stub import (
    CONFIG,
    FIRST_IDENTITY,
    IDENTITY,
    INITIAL_POS,
    PERMISSION,
    QIITA_LIST,
    RESULTS,
    RUN_ID,
    SECOND_IDENTITY,
    ZENN_ARTICLE,
    ZENN_LIST,
    AnalysisStub,
    DictionaryEntry,
    Settings,
    qiita_article,
    served_on_loopback,
    zenn_article,
)
from acceptance.article_media_stub import (
    QIITA,
    ZENN,
    PublishedArticle,
    Reply,
    answer_after,
    answer_in_pieces,
    answer_unexpected_shape,
    answer_with_status,
    refuse_connection,
)
from acceptance.fast_forward_loop import run_fast_forward
from acceptance.registered_results import RegisteredArticle, Results, Unit

if TYPE_CHECKING:
    from collections.abc import Sequence

SUCCESS = 0
FAILURE = 1
UNSET = ""
JST = timezone(timedelta(hours=9))
SOME_DAY = datetime(2026, 4, 1, 9, 0, tzinfo=JST)
MOST_WORDS = 300
COMMAND_TIMEOUT_SECONDS = 120

ALL_POS = (
    "名詞",
    "代名詞",
    "形状詞",
    "連体詞",
    "副詞",
    "接続詞",
    "感動詞",
    "動詞",
    "形容詞",
    "助動詞",
    "助詞",
    "接頭辞",
    "接尾辞",
    "記号",
    "補助記号",
    "空白",
)

# --- four articles, and their units counted by hand

# The two pairs lie on either side of midnight in Japan on New Year's Eve: UTC would
# put NEW_YEAR_QIITA and NEW_YEAR_ZENN into the year before.
OLD_YEAR_QIITA = qiita_article(
    "qb02",
    "猫の散歩",
    "<p>猫が走った。</p>",
    datetime(2024, 12, 31, 23, 59, 59, tzinfo=JST),
)
NEW_YEAR_QIITA = qiita_article(
    "qa01",
    "雲海",
    "<p>雲海を眺める。</p><p>猫も眺める。</p>",
    datetime(2025, 1, 1, 0, 0, tzinfo=JST),
)
OLD_YEAR_ZENN = zenn_article(
    "autumn",
    "秋の庭",
    "<p>庭に猫。</p>",
    datetime(2025, 12, 31, 14, 59, 59, 999000, tzinfo=UTC),
)
NEW_YEAR_ZENN = zenn_article(
    "garden",
    "朝の庭",
    "<p>庭を走る。</p>",
    datetime(2025, 12, 31, 15, 0, tzinfo=UTC),
)
# Neither the order of the keys nor that of the dates.
FOUR_ARTICLES = (OLD_YEAR_QIITA, NEW_YEAR_QIITA, NEW_YEAR_ZENN, OLD_YEAR_ZENN)

QIITA_WORDS = (("猫", 3), ("眺める", 2), ("雲海", 2), ("散歩", 1), ("走る", 1))
ZENN_WORDS = (("庭", 4), ("朝", 1), ("猫", 1), ("秋", 1), ("走る", 1))
OLD_YEAR_QIITA_WORDS = (("猫", 2), ("散歩", 1), ("走る", 1))
NEW_YEAR_QIITA_WORDS = (("眺める", 2), ("雲海", 2), ("猫", 1))
OLD_YEAR_ZENN_WORDS = (("庭", 2), ("猫", 1), ("秋", 1))
NEW_YEAR_ZENN_WORDS = (("庭", 2), ("朝", 1), ("走る", 1))

QIITA_UNIT = Unit("source", "qiita", "Qiita", 2, 9, 5, QIITA_WORDS)
ZENN_UNIT = Unit("source", "zenn", "Zenn", 2, 8, 5, ZENN_WORDS)
OLD_YEAR_QIITA_UNIT = Unit(
    "article", "qiita:qb02", "猫の散歩", 1, 4, 3, OLD_YEAR_QIITA_WORDS
)
NEW_YEAR_QIITA_UNIT = Unit(
    "article", "qiita:qa01", "雲海", 1, 5, 3, NEW_YEAR_QIITA_WORDS
)
OLD_YEAR_ZENN_UNIT = Unit(
    "article", "zenn:autumn", "秋の庭", 1, 4, 3, OLD_YEAR_ZENN_WORDS
)
NEW_YEAR_ZENN_UNIT = Unit(
    "article", "zenn:garden", "朝の庭", 1, 4, 3, NEW_YEAR_ZENN_WORDS
)

UNITS_OF_BOTH = (
    Unit(
        "all",
        "all",
        "全記事",
        4,
        17,
        8,
        (
            ("庭", 4),
            ("猫", 4),
            ("眺める", 2),
            ("走る", 2),
            ("雲海", 2),
            ("散歩", 1),
            ("朝", 1),
            ("秋", 1),
        ),
    ),
    QIITA_UNIT,
    ZENN_UNIT,
    Unit("year", "2024", "2024年", 1, 4, 3, OLD_YEAR_QIITA_WORDS),
    Unit(
        "year",
        "2025",
        "2025年",
        2,
        9,
        5,
        (("庭", 2), ("猫", 2), ("眺める", 2), ("雲海", 2), ("秋", 1)),
    ),
    Unit("year", "2026", "2026年", 1, 4, 3, NEW_YEAR_ZENN_WORDS),
    NEW_YEAR_QIITA_UNIT,
    OLD_YEAR_QIITA_UNIT,
    OLD_YEAR_ZENN_UNIT,
    NEW_YEAR_ZENN_UNIT,
)
UNITS_OF_QIITA = (
    Unit("all", "all", "全記事", 2, 9, 5, QIITA_WORDS),
    QIITA_UNIT,
    Unit("year", "2024", "2024年", 1, 4, 3, OLD_YEAR_QIITA_WORDS),
    Unit("year", "2025", "2025年", 1, 5, 3, NEW_YEAR_QIITA_WORDS),
    NEW_YEAR_QIITA_UNIT,
    OLD_YEAR_QIITA_UNIT,
)
UNITS_OF_ZENN = (
    Unit("all", "all", "全記事", 2, 8, 5, ZENN_WORDS),
    ZENN_UNIT,
    Unit("year", "2025", "2025年", 1, 4, 3, OLD_YEAR_ZENN_WORDS),
    Unit("year", "2026", "2026年", 1, 4, 3, NEW_YEAR_ZENN_WORDS),
    OLD_YEAR_ZENN_UNIT,
    NEW_YEAR_ZENN_UNIT,
)

# 301 different words in the order of their code points. None is in the dictionary, so
# each is one noun of its own.
_CONSONANTS = "bcdfghjklmnpqrstvwxz"
MADE_UP_WORDS = tuple(
    f"zq{first}{second}" for first, second in product(_CONSONANTS, repeat=2)
)[: MOST_WORDS + 1]


# --- helpers


def _run(stub: AnalysisStub) -> int:
    """Analyze, and fail if a request was not one the design allows."""
    program = import_module("tech_blog_wordcloud.analyze")
    code: int = run_fast_forward(
        program.analyze(RUN_ID, stub.worker_url, environ=stub.environ, transport=stub)
    )
    assert stub.unexpected == []
    assert stub.refused == []
    return code


def _analyze(stub: AnalysisStub) -> Results:
    """Analyze successfully and return the one registration."""
    assert _run(stub) == SUCCESS
    (results,) = stub.registered
    return results


def _article(*sentences: str, title: str = "朝") -> PublishedArticle:
    """Write an article whose title is one countable word."""
    html = "".join(f"<p>{sentence}</p>" for sentence in sentences)
    return qiita_article("only", title, html, SOME_DAY)


def _count(article: PublishedArticle, settings: Settings | None = None) -> Unit:
    """Return the unit of the only article."""
    return _analyze(AnalysisStub([article], settings)).unit("article", "qiita:only")


def _once(words: Sequence[str]) -> tuple[tuple[str, int], ...]:
    return tuple((word, 1) for word in words)


def _registered(articles: Sequence[PublishedArticle]) -> tuple[RegisteredArticle, ...]:
    return tuple(
        RegisteredArticle(
            source=article.source,
            source_id=article.source_id,
            title=article.title,
            url=article.url,
            published_at=article.published_at,
        )
        for article in articles
    )


# --- AC 1 to 5: which words are counted


@pytest.mark.parametrize(
    ("included_pos", "expected"),
    [
        pytest.param(
            INITIAL_POS,
            {"朝", "猫", "静か", "走る", "赤い", "花", "庭", "咲く"},
            id="initial-four",
        ),
        pytest.param(
            (*INITIAL_POS, "副詞"),
            {"朝", "猫", "とても", "静か", "走る", "赤い", "花", "庭", "咲く"},
            id="with-adverbs",
        ),
        pytest.param(("名詞",), {"朝", "猫", "花", "庭"}, id="nouns"),
        pytest.param(("形容詞",), {"赤い"}, id="adjectives"),
        pytest.param(("助詞",), {"から"}, id="particles"),
    ],
)
def test_ac1_only_the_parts_of_speech_of_the_settings_are_counted(
    included_pos: tuple[str, ...], expected: set[str]
) -> None:
    """Each word is counted exactly when its part of speech is in the settings."""
    article = _article("猫がとても静かに走った。", "庭から赤い花が咲いた。")

    unit = _count(article, Settings(included_pos=included_pos))

    assert dict(unit.words) == dict.fromkeys(expected, 1)


def test_ac2_inflections_and_spellings_are_added_up_as_one_word() -> None:
    """Each word is counted under its normalized form."""
    article = _article("昨日は走った。今日も走る。", "サーバとサーバー")

    unit = _count(article)

    assert dict(unit.words) == {"走る": 2, "サーバー": 2, "朝": 1, "昨日": 1, "今日": 1}


@pytest.mark.parametrize(
    ("excluded", "expected"),
    [
        pytest.param((), {"朝": 1, "猫": 1, "走る": 2, "雲海": 1}, id="nothing"),
        pytest.param(
            ("走る",), {"朝": 1, "猫": 1, "雲海": 1}, id="the-normalized-form"
        ),
        pytest.param(
            ("朝", "雲海"), {"猫": 1, "走る": 2}, id="several-and-in-the-title"
        ),
        pytest.param(
            ("走った",),
            {"朝": 1, "猫": 1, "走る": 2, "雲海": 1},
            id="an-inflection-excludes-nothing",
        ),
        pytest.param(
            ("雲",),
            {"朝": 1, "猫": 1, "走る": 2, "雲海": 1},
            id="a-part-of-a-word-excludes-nothing",
        ),
    ],
)
def test_ac3_excluded_words_are_not_counted(
    excluded: tuple[str, ...], expected: dict[str, int]
) -> None:
    """A word goes, from the statistics too, when its whole normalized form matches."""
    article = _article("猫が走った。", "雲海を走る。")

    unit = _count(article, Settings(excluded_words=excluded))

    assert dict(unit.words) == expected
    assert unit.total_tokens == sum(expected.values())
    assert unit.distinct_tokens == len(expected)


@pytest.mark.parametrize(
    ("entry", "sentence", "split"),
    [
        pytest.param(
            DictionaryEntry(
                "架空雲海計画", "カクウウンカイケイカク", "架空雲海計画", "proper"
            ),
            "猫が架空雲海計画を眺める。",
            {"架空", "雲海", "計画"},
            id="proper-noun",
        ),
        pytest.param(
            DictionaryEntry("庭園手帳", "テイエンテチョウ", "庭園手帳", "common"),
            "猫が庭園手帳を眺める。",
            {"庭園", "手帳"},
            id="common-noun",
        ),
        pytest.param(
            DictionaryEntry("雲海手帳", "ウンカイテチョウ", "雲海ノート"),
            "猫が雲海手帳を眺める。",
            {"雲海", "手帳"},
            id="another-normalized-form",
        ),
        pytest.param(
            DictionaryEntry("朝霧手帳", "アサギリテチョウ", "朝霧,手帳"),
            "猫が朝霧手帳を眺める。",
            {"朝霧", "手帳"},
            id="normalized-form-with-a-comma",
        ),
        pytest.param(
            DictionaryEntry("Kumo Memo", "クモメモ", "Kumo Memo"),
            "猫がＫＵＭＯ ＭＥＭＯを眺める。",
            {"KUMO", "MEMO"},
            id="another-case-and-width",
        ),
    ],
)
def test_ac4_a_word_of_the_user_dictionary_is_counted_whole(
    entry: DictionaryEntry, sentence: str, split: set[str]
) -> None:
    """The same sentence is split without the entry and kept whole with it."""
    others = {"朝", "猫", "眺める"}

    without = _count(_article(sentence))
    registered = _count(_article(sentence), Settings(user_dictionary=(entry,)))

    assert dict(without.words) == dict.fromkeys(others | split, 1)
    assert dict(registered.words) == dict.fromkeys(others | {entry.normalized_form}, 1)


@pytest.mark.parametrize(
    "dropped",
    [
        pytest.param(("猫 庭",), id="space"),
        pytest.param(("猫", "庭", "。", "!?", "★", "😀", "※"), id="symbols"),
        pytest.param(("猫", "庭", "々", "ー"), id="marks-that-repeat-or-lengthen"),
        pytest.param(("猫", "庭", "3", "三", "1.2", "12:30"), id="numbers"),
        pytest.param(("猫が庭へ",), id="one-hiragana"),
    ],
)
def test_ac5_spaces_symbols_numbers_and_single_hiragana_are_not_counted(
    dropped: tuple[str, ...],
) -> None:
    """They go even when every part of speech is counted; other words stay."""
    article = _article(*dropped, "雲海から")

    unit = _count(article, Settings(included_pos=ALL_POS))

    # One kanji is a word, and so is a particle of two hiragana.
    assert dict(unit.words) == dict.fromkeys(("朝", "猫", "庭", "雲海", "から"), 1)
    assert unit.total_tokens == len(unit.words)


# --- AC 6 and 7: the units


def test_ac6_there_is_a_unit_for_all_each_medium_year_and_article() -> None:
    """The years are those of Japan, also within hours of the new year."""
    results = _analyze(AnalysisStub(FOUR_ARTICLES))

    assert results.units == UNITS_OF_BOTH
    assert results.articles == _registered(
        (NEW_YEAR_QIITA, OLD_YEAR_QIITA, OLD_YEAR_ZENN, NEW_YEAR_ZENN)
    )
    assert results.failed_sources == ()


@pytest.mark.parametrize(
    ("articles", "settings", "expected"),
    [
        pytest.param(
            (OLD_YEAR_QIITA, NEW_YEAR_QIITA),
            Settings(),
            UNITS_OF_QIITA,
            id="zenn-without-articles",
        ),
        pytest.param(
            (OLD_YEAR_ZENN, NEW_YEAR_ZENN),
            Settings(),
            UNITS_OF_ZENN,
            id="qiita-without-articles",
        ),
        pytest.param(
            FOUR_ARTICLES,
            Settings(zenn_username=UNSET),
            UNITS_OF_QIITA,
            id="zenn-without-an-account",
        ),
        pytest.param(
            FOUR_ARTICLES,
            Settings(qiita_user_id=UNSET),
            UNITS_OF_ZENN,
            id="qiita-without-an-account",
        ),
    ],
)
def test_ac6_a_medium_or_year_without_articles_has_no_unit(
    articles: tuple[PublishedArticle, ...],
    settings: Settings,
    expected: tuple[Unit, ...],
) -> None:
    """Only the units that have articles are registered, and nothing has failed."""
    results = _analyze(AnalysisStub(articles, settings))

    assert results.units == expected
    assert results.failed_sources == ()


@pytest.mark.parametrize(
    ("endpoint", "failed", "expected", "articles"),
    [
        pytest.param(
            QIITA_LIST,
            QIITA,
            UNITS_OF_ZENN,
            (OLD_YEAR_ZENN, NEW_YEAR_ZENN),
            id="qiita",
        ),
        pytest.param(
            ZENN_LIST,
            ZENN,
            UNITS_OF_QIITA,
            (NEW_YEAR_QIITA, OLD_YEAR_QIITA),
            id="zenn",
        ),
        pytest.param(
            ZENN_ARTICLE,
            ZENN,
            UNITS_OF_QIITA,
            (NEW_YEAR_QIITA, OLD_YEAR_QIITA),
            id="zenn-half-way",
        ),
    ],
)
def test_ac7_when_one_medium_fails_the_units_are_made_of_the_other(
    endpoint: str,
    failed: str,
    expected: tuple[Unit, ...],
    articles: tuple[PublishedArticle, ...],
) -> None:
    """All articles and the shared year count the other medium alone."""
    stub = AnalysisStub(FOUR_ARTICLES, replies={endpoint: answer_with_status(503)})

    results = _analyze(stub)

    assert results.failed_sources == (failed,)
    assert results.units == expected
    assert results.articles == _registered(articles)


@pytest.mark.parametrize(
    "settings",
    [
        pytest.param(Settings(), id="both"),
        pytest.param(Settings(zenn_username=UNSET), id="the-only-account"),
    ],
)
def test_design_nothing_is_registered_when_every_medium_fails(
    settings: Settings,
) -> None:
    """The analysis fails, so that the last results stay."""
    stub = AnalysisStub(
        FOUR_ARTICLES,
        settings,
        replies={
            QIITA_LIST: answer_with_status(503),
            ZENN_LIST: answer_with_status(503),
        },
    )

    assert _run(stub) == FAILURE
    assert QIITA_LIST in stub.calls
    assert RESULTS not in stub.calls


def test_design_nothing_is_done_without_any_account() -> None:
    """With both accounts unset, reading the settings is all and it succeeds."""
    settings = Settings(qiita_user_id=UNSET, zenn_username=UNSET)
    stub = AnalysisStub(FOUR_ARTICLES, settings)

    assert _run(stub) == SUCCESS
    assert stub.calls == [FIRST_IDENTITY, CONFIG]


# --- AC 8 and 9: the words of a unit and its statistics


@pytest.mark.parametrize("size", [MOST_WORDS, MOST_WORDS + 1])
def test_ac8_a_unit_holds_at_most_300_words_and_its_statistics_hold_all(
    size: int,
) -> None:
    """Of 301 equally frequent words the last one goes, but is still counted."""
    title, *sentences = MADE_UP_WORDS[:size]

    results = _analyze(AnalysisStub([_article(*sentences, title=title)]))

    assert [unit.type for unit in results.units] == ["all", "source", "year", "article"]
    for unit in results.units:
        assert unit.words == _once(MADE_UP_WORDS[:MOST_WORDS])
        assert (unit.total_tokens, unit.distinct_tokens) == (size, size)


def test_ac8_a_word_cut_from_one_article_still_counts_for_all_articles() -> None:
    """Units are added up from every word, not from the 300 an article shows."""
    title, *sentences = MADE_UP_WORDS
    last = MADE_UP_WORDS[-1]
    long = qiita_article(
        "long", title, "".join(f"<p>{word}</p>" for word in sentences), SOME_DAY
    )
    short = zenn_article("short", last, f"<p>{last}</p>", SOME_DAY)

    results = _analyze(AnalysisStub([long, short]))

    assert last not in dict(results.unit("article", "qiita:long").words)
    everything = results.unit("all", "all")
    assert everything.words == ((last, 3), *_once(MADE_UP_WORDS[: MOST_WORDS - 1]))
    assert (everything.total_tokens, everything.distinct_tokens) == (303, 301)


def test_ac8_equally_frequent_words_are_ordered_by_code_point() -> None:
    """U+FA11 comes before U+20BB7, which UTF-16 would order the other way round."""
    dictionary = (
        DictionaryEntry("雲海手帳", "ウンカイテチョウ", "\U00020bb7"),
        DictionaryEntry("庭園手帳", "テイエンテチョウ", "\ufa11"),
    )
    article = _article("雲海手帳", "庭園手帳", "猫", "散歩と散歩")

    unit = _count(article, Settings(user_dictionary=dictionary))

    assert unit.words == (
        ("散歩", 2),
        ("朝", 1),
        ("猫", 1),
        ("\ufa11", 1),
        ("\U00020bb7", 1),
    )


def test_ac9_the_statistics_agree_with_the_words_of_every_unit() -> None:
    """Where no word was cut, the words add up to the statistics."""
    before = datetime.now(UTC)

    results = _analyze(AnalysisStub(FOUR_ARTICLES))

    assert len(results.units) == len(UNITS_OF_BOTH)
    for unit in results.units:
        assert unit.total_tokens == sum(frequency for _, frequency in unit.words)
        assert unit.distinct_tokens == len(unit.words)
    assert {(unit.type, unit.key): unit.article_count for unit in results.units} == {
        ("all", "all"): 4,
        ("source", "qiita"): 2,
        ("source", "zenn"): 2,
        ("year", "2024"): 1,
        ("year", "2025"): 2,
        ("year", "2026"): 1,
        ("article", "qiita:qa01"): 1,
        ("article", "qiita:qb02"): 1,
        ("article", "zenn:autumn"): 1,
        ("article", "zenn:garden"): 1,
    }
    # The time may have been registered in whole seconds.
    assert before - timedelta(seconds=1) <= results.analyzed_at <= datetime.now(UTC)


# --- AC 10: the same results every time


def test_ac10_the_same_articles_and_settings_register_the_same_results() -> None:
    """Neither another run nor another order of the articles changes anything."""
    settings = Settings(
        excluded_words=("散歩",),
        user_dictionary=(DictionaryEntry("雲海", "ウンカイ", "くもの海"),),
    )
    stubs = (
        AnalysisStub(FOUR_ARTICLES, settings),
        AnalysisStub(FOUR_ARTICLES, settings),
        AnalysisStub(FOUR_ARTICLES[::-1], settings),
        AnalysisStub(FOUR_ARTICLES[::-1], settings, zenn_page_size=1),
    )

    first, *others = [replace(_analyze(stub), analyzed_at=SOME_DAY) for stub in stubs]

    assert ("くもの海", 2) in first.unit("all", "all").words
    assert [unit.type for unit in first.units] == [unit.type for unit in UNITS_OF_BOTH]
    assert others == [first] * len(others)


# --- AC 11: failures and what is written


@pytest.mark.parametrize(
    ("endpoint", "failure"),
    [
        pytest.param(CONFIG, refuse_connection, id="no-connection"),
        pytest.param(CONFIG, answer_with_status(302), id="status-302"),
        pytest.param(CONFIG, answer_with_status(401), id="status-401"),
        pytest.param(CONFIG, answer_with_status(500), id="status-500"),
        pytest.param(CONFIG, answer_unexpected_shape, id="unexpected-json-shape"),
        pytest.param(CONFIG, answer_after(61), id="silent-for-61-seconds"),
        # Neither the silence nor the body alone takes 60 seconds.
        pytest.param(
            CONFIG,
            answer_in_pieces(silent=30, trickling=31),
            id="trickling-for-61-seconds",
        ),
        pytest.param(FIRST_IDENTITY, refuse_connection, id="issuer-no-connection"),
        pytest.param(FIRST_IDENTITY, answer_with_status(500), id="issuer-status-500"),
    ],
)
def test_ac11_without_the_settings_the_analysis_fails(
    endpoint: str, failure: Reply
) -> None:
    """It asks once, and neither the media nor the registration follow."""
    stub = AnalysisStub(FOUR_ARTICLES, replies={endpoint: failure})

    assert _run(stub) == FAILURE
    assert stub.calls == [FIRST_IDENTITY, CONFIG][: 1 + (endpoint == CONFIG)]


@pytest.mark.parametrize(
    ("endpoint", "failure"),
    [
        pytest.param(RESULTS, refuse_connection, id="no-connection"),
        pytest.param(RESULTS, answer_with_status(302), id="status-302"),
        pytest.param(RESULTS, answer_with_status(400), id="status-400"),
        pytest.param(RESULTS, answer_with_status(409), id="status-409"),
        pytest.param(RESULTS, answer_with_status(500), id="status-500"),
        pytest.param(RESULTS, answer_after(61), id="silent-for-61-seconds"),
        pytest.param(SECOND_IDENTITY, refuse_connection, id="issuer-no-connection"),
        pytest.param(SECOND_IDENTITY, answer_with_status(500), id="issuer-status-500"),
    ],
)
def test_ac11_when_the_results_are_not_accepted_the_analysis_fails(
    endpoint: str, failure: Reply
) -> None:
    """It fails after one attempt, although everything before it went well."""
    stub = AnalysisStub(FOUR_ARTICLES, replies={endpoint: failure})

    assert _run(stub) == FAILURE
    assert stub.calls.count(SECOND_IDENTITY) == 1
    assert [results.units for results in stub.registered] == (
        [UNITS_OF_BOTH] if endpoint == RESULTS else []
    )


def test_design_answers_within_60_seconds_are_not_a_failure() -> None:
    """A slow issuer and a slow Worker are waited for."""
    slow = answer_after(59)
    stub = AnalysisStub(
        FOUR_ARTICLES,
        replies={FIRST_IDENTITY: slow, CONFIG: slow, SECOND_IDENTITY: slow},
    )

    assert _analyze(stub).units == UNITS_OF_BOTH


async def _repeat_the_request(request: httpx.Request, _body: bytes) -> httpx.Response:
    """Refuse the way a server does that quotes what it was sent."""
    return httpx.Response(400, content=await request.aread())


@pytest.mark.parametrize(
    ("replies", "code"),
    [
        pytest.param({}, SUCCESS, id="success"),
        pytest.param(
            {ZENN_ARTICLE: answer_with_status(503)}, SUCCESS, id="one-medium-fails"
        ),
        pytest.param({RESULTS: _repeat_the_request}, FAILURE, id="results-refused"),
        pytest.param({RESULTS: refuse_connection}, FAILURE, id="results-not-sent"),
        pytest.param({RESULTS: answer_after(61)}, FAILURE, id="results-too-slow"),
    ],
)
def test_ac11_the_articles_never_appear_in_the_output(
    replies: dict[str, Reply],
    code: int,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Neither text, titles and words nor the identities reach the streams."""
    entry = DictionaryEntry("架空雲海計画", "カクウウンカイケイカク", "架空雲海計画")
    article = qiita_article("qc03", "夕霧", "<p>架空雲海計画を眺める。</p>", SOME_DAY)
    stub = AnalysisStub(
        [article, *FOUR_ARTICLES],
        Settings(user_dictionary=(entry,)),
        replies=replies,
    )
    # pytest takes the place of the handler that would write log records to stderr.
    caplog.set_level("INFO")

    assert _run(stub) == code

    (results,) = stub.registered
    words = dict(results.unit("all", "all").words)
    assert {"架空雲海計画", "夕霧", "眺める", "散歩"} <= set(words)
    streams = capfd.readouterr()
    written = streams.out + streams.err + caplog.text
    secret = [*words, "走った", PERMISSION, IDENTITY]
    assert [text for text in secret if text in written] == []


# --- the command


@pytest.mark.parametrize(
    ("replies", "code"),
    [
        pytest.param({}, SUCCESS, id="success"),
        pytest.param({CONFIG: answer_with_status(500)}, FAILURE, id="failure"),
    ],
)
def test_design_the_command_takes_its_arguments_and_exits_with_the_code(
    replies: dict[str, Reply], code: int
) -> None:
    """`python -m tech_blog_wordcloud analyze` asks the Worker it is given.

    Without accounts it has no reason to contact a medium.
    """
    settings = Settings(qiita_user_id=UNSET, zenn_username=UNSET)
    with served_on_loopback(settings, replies) as stub:
        completed = subprocess.run(  # noqa: S603 -- the arguments are fixed here
            [
                sys.executable,
                "-m",
                "tech_blog_wordcloud",
                "analyze",
                "--run-id",
                str(RUN_ID),
                "--worker-url",
                stub.worker_url,
            ],
            env={**os.environ, **stub.environ, "NO_PROXY": "*", "no_proxy": "*"},
            capture_output=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )

    written = (completed.stdout + completed.stderr).decode("utf-8", "replace")
    assert stub.calls == [FIRST_IDENTITY, CONFIG], written
    assert stub.unexpected == []
    assert stub.refused == []
    assert completed.returncode == code, written
    assert PERMISSION not in written
    assert IDENTITY not in written
