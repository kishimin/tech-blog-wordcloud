"""Add up the words of the articles into the units of docs/design.md 3.2 and 4.4."""

from collections import Counter
from datetime import UTC, datetime, timedelta, timezone

from tech_blog_wordcloud.aggregate import MOST_WORDS, CountedArticle, Unit, aggregate
from tech_blog_wordcloud.article_model import Article
from tech_blog_wordcloud.spelling import Word

JST = timezone(timedelta(hours=9))
SOME_DAY = datetime(2025, 4, 1, 9, 0, tzinfo=JST)


def _counted(
    source: str,
    source_id: str,
    words: dict[str, int],
    *,
    title: str = "題",
    published_at: datetime = SOME_DAY,
) -> CountedArticle:
    article = Article(
        source=source,
        source_id=source_id,
        title=title,
        url=f"https://example.com/{source_id}",
        published_at=published_at,
        html="<p>ignored</p>",
    )
    return _spelled(article, {Word(word, word): n for word, n in words.items()})


def _spelled(article: Article, words: dict[Word, int]) -> CountedArticle:
    return CountedArticle(article, Counter(words))


def _unit(units: list[Unit], kind: str, key: str) -> Unit:
    (found,) = [unit for unit in units if (unit.type, unit.key) == (kind, key)]
    return found


# --- which units there are


def test_no_articles_make_no_units() -> None:
    """A unit exists only where there is an article."""
    assert aggregate([]) == []


def test_one_article_makes_a_unit_of_each_kind_in_the_order_of_the_design() -> None:
    """All, medium, year, article, with the names the pages show."""
    units = aggregate([_counted("qiita", "abc", {"猫": 2, "庭": 1}, title="猫の庭")])

    assert units == [
        Unit("all", "all", "全記事", 1, 3, 2, (("猫", 2), ("庭", 1))),
        Unit("source", "qiita", "Qiita", 1, 3, 2, (("猫", 2), ("庭", 1))),
        Unit("year", "2025", "2025年", 1, 3, 2, (("猫", 2), ("庭", 1))),
        Unit("article", "qiita:abc", "猫の庭", 1, 3, 2, (("猫", 2), ("庭", 1))),
    ]


def test_a_medium_without_articles_has_no_unit() -> None:
    """Only Zenn has an article here."""
    units = aggregate([_counted("zenn", "z1", {"庭": 1})])

    assert [(unit.type, unit.key) for unit in units] == [
        ("all", "all"),
        ("source", "zenn"),
        ("year", "2025"),
        ("article", "zenn:z1"),
    ]
    assert _unit(units, "source", "zenn").label == "Zenn"


def test_units_are_ordered_by_kind_and_then_by_key_whatever_the_input_order() -> None:
    """Media, years and articles come in the order of their keys."""
    zenn_2026 = _counted(
        "zenn", "b", {"庭": 1}, published_at=datetime(2026, 1, 1, tzinfo=JST)
    )
    qiita_2025_b = _counted("qiita", "b", {"猫": 1})
    qiita_2025_a = _counted("qiita", "a", {"猫": 1})
    qiita_2024 = _counted(
        "qiita", "c", {"猫": 1}, published_at=datetime(2024, 6, 1, tzinfo=JST)
    )

    forward = aggregate([qiita_2024, qiita_2025_a, qiita_2025_b, zenn_2026])
    backward = aggregate([zenn_2026, qiita_2025_b, qiita_2025_a, qiita_2024])

    assert backward == forward
    assert [(unit.type, unit.key) for unit in forward] == [
        ("all", "all"),
        ("source", "qiita"),
        ("source", "zenn"),
        ("year", "2024"),
        ("year", "2025"),
        ("year", "2026"),
        ("article", "qiita:a"),
        ("article", "qiita:b"),
        ("article", "qiita:c"),
        ("article", "zenn:b"),
    ]


def test_the_year_is_the_year_in_japan() -> None:
    """15:00 UTC on the last day of the year is already the next year in Japan."""
    before = _counted(
        "qiita",
        "old",
        {"猫": 1},
        published_at=datetime(2025, 12, 31, 14, 59, 59, 999000, tzinfo=UTC),
    )
    after = _counted(
        "qiita",
        "new",
        {"猫": 1},
        published_at=datetime(2025, 12, 31, 15, 0, tzinfo=UTC),
    )

    units = aggregate([before, after])

    assert _unit(units, "year", "2025").article_count == 1
    assert _unit(units, "year", "2026").article_count == 1


# --- what a unit holds


def test_a_unit_adds_up_the_words_and_the_articles_of_its_articles() -> None:
    """Frequencies are summed, and the articles are counted."""
    units = aggregate(
        [
            _counted("qiita", "a", {"猫": 2, "庭": 1}),
            _counted("zenn", "b", {"猫": 1, "雲": 4}),
        ]
    )

    assert _unit(units, "all", "all") == Unit(
        "all", "all", "全記事", 2, 8, 3, (("雲", 4), ("猫", 3), ("庭", 1))
    )
    assert _unit(units, "source", "zenn").article_count == 1
    assert _unit(units, "year", "2025").article_count == 2


def test_an_article_without_words_still_makes_its_units() -> None:
    """It counts as an article, with no words and no tokens."""
    units = aggregate([_counted("qiita", "empty", {})])

    assert _unit(units, "article", "qiita:empty") == Unit(
        "article", "qiita:empty", "題", 1, 0, 0, ()
    )
    assert _unit(units, "all", "all").article_count == 1


def test_words_are_ordered_by_frequency_and_then_by_code_point() -> None:
    """U+FA11 comes before U+20BB7, which UTF-16 would order the other way round."""
    units = aggregate(
        [_counted("qiita", "a", {"\U00020bb7": 1, "\ufa11": 1, "猫": 2, "b": 1})]
    )

    assert _unit(units, "all", "all").words == (
        ("猫", 2),
        ("b", 1),
        ("\ufa11", 1),
        ("\U00020bb7", 1),
    )


def test_each_unit_shows_the_spelling_its_own_articles_use_most() -> None:
    """The statistics count one word, whatever its spellings are."""
    kana, kanji = Word("出来る", "できる"), Word("出来る", "出来る")
    in_kana = _spelled(_counted("qiita", "a", {}).article, {kana: 2})
    in_kanji = _spelled(_counted("zenn", "b", {}).article, {kanji: 1})

    units = aggregate([in_kana, in_kanji])

    assert _unit(units, "all", "all").words == (("できる", 3),)
    assert _unit(units, "article", "qiita:a").words == (("できる", 2),)
    assert _unit(units, "article", "zenn:b").words == (("出来る", 1),)
    assert _unit(units, "all", "all").distinct_tokens == 1
    assert _unit(units, "all", "all").total_tokens == 3


def test_words_that_look_the_same_stay_two_words_in_the_statistics() -> None:
    """The statistics count normalized forms, whatever the unit shows."""
    article = _counted("qiita", "a", {}).article
    words = {Word("居る", "いる"): 2, Word("要る", "いる"): 1}

    unit = _unit(aggregate([_spelled(article, words)]), "all", "all")

    assert unit.words == (("いる", 3),)
    assert (unit.total_tokens, unit.distinct_tokens) == (3, 2)


def test_equally_frequent_words_are_ordered_by_the_spelling_that_is_shown() -> None:
    """The normalized forms would put them the other way round."""
    article = _counted("qiita", "a", {}).article
    words = {Word("為る", "する"): 1, Word("庭", "庭"): 1}

    units = aggregate([_spelled(article, words)])

    assert _unit(units, "all", "all").words == (("する", 1), ("庭", 1))


def test_a_unit_keeps_the_300_most_frequent_words_and_counts_all_of_them() -> None:
    """The statistics are taken before the words are cut."""
    names = [f"w{number:03d}" for number in range(MOST_WORDS + 1)]
    units = aggregate([_counted("qiita", "a", dict.fromkeys(names, 1))])

    unit = _unit(units, "all", "all")

    assert MOST_WORDS == 300
    assert unit.words == tuple((name, 1) for name in names[:MOST_WORDS])
    assert (unit.total_tokens, unit.distinct_tokens) == (301, 301)


def test_a_unit_of_exactly_300_words_keeps_them_all() -> None:
    """The limit is inclusive."""
    names = [f"w{number:03d}" for number in range(MOST_WORDS)]

    unit = _unit(
        aggregate([_counted("qiita", "a", dict.fromkeys(names, 1))]), "all", "all"
    )

    assert len(unit.words) == MOST_WORDS


def test_a_word_cut_from_one_article_still_counts_for_the_units_above_it() -> None:
    """The units are added up from every word of an article, not from its 300."""
    names = [f"w{number:03d}" for number in range(MOST_WORDS + 1)]
    last = names[-1]
    long = _counted("qiita", "long", dict.fromkeys(names, 1))
    short = _counted("zenn", "short", {last: 1})

    units = aggregate([long, short])

    assert last not in dict(_unit(units, "article", "qiita:long").words)
    assert _unit(units, "all", "all").words[0] == (last, 2)
    assert _unit(units, "all", "all").distinct_tokens == 301
