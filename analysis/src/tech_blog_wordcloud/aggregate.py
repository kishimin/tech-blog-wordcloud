"""Add up the words of the articles into units (docs/design.md 3.2 and 4.4)."""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta, timezone

from tech_blog_wordcloud.article_model import Article
from tech_blog_wordcloud.spelling import Word, add_up

# A unit shows this many words, but its statistics count all of them.
MOST_WORDS = 300

# The year of an article is the year in Japan.
_JAPAN = timezone(timedelta(hours=9))
_SOURCE_NAMES = {"qiita": "Qiita", "zenn": "Zenn"}


@dataclass(frozen=True)
class CountedArticle:
    """An article and how often each of its words appears in each spelling."""

    article: Article
    words: Mapping[Word, int]


@dataclass(frozen=True)
class Unit:
    """What one word cloud shows, with its statistics."""

    type: str
    key: str
    label: str
    article_count: int
    total_tokens: int
    distinct_tokens: int
    words: tuple[tuple[str, int], ...]


def aggregate(counted: Sequence[CountedArticle]) -> list[Unit]:
    """Return the units, in the order all, media, years and articles.

    Within a kind the units follow their keys, and the articles follow their medium
    and id, so that the order the articles came in changes nothing.
    """
    ordered = sorted(
        counted, key=lambda item: (item.article.source, item.article.source_id)
    )
    if not ordered:
        return []
    units = [_unit("all", "all", "全記事", ordered)]
    for source in sorted({item.article.source for item in ordered}):
        members = [item for item in ordered if item.article.source == source]
        units.append(_unit("source", source, _SOURCE_NAMES[source], members))
    for year in sorted({_year_of(item) for item in ordered}):
        members = [item for item in ordered if _year_of(item) == year]
        units.append(_unit("year", f"{year:04d}", f"{year}年", members))
    units.extend(
        _unit(
            "article",
            f"{item.article.source}:{item.article.source_id}",
            item.article.title,
            [item],
        )
        for item in ordered
    )
    return units


def _year_of(item: CountedArticle) -> int:
    return item.article.published_at.astimezone(_JAPAN).year


def _unit(kind: str, key: str, label: str, members: Iterable[CountedArticle]) -> Unit:
    members = list(members)
    counts: Counter[Word] = Counter()
    for item in members:
        counts.update(item.words)
    frequencies = add_up(counts)
    # The frequency first and, among equal ones, the code points of the word, which
    # is how Python compares strings.
    ranked = sorted(frequencies.items(), key=lambda pair: (-pair[1], pair[0]))
    return Unit(
        type=kind,
        key=key,
        label=label,
        article_count=len(members),
        total_tokens=sum(frequencies.values()),
        distinct_tokens=len(frequencies),
        words=tuple(ranked[:MOST_WORDS]),
    )
