"""Reads the body of `PUT /api/internal/results` as strictly as its contract."""

# The rules are those of docs/api-design.md. The real Worker is TypeScript and cannot
# run here, so a body it would refuse has to be refused by this reader instead.
#
# It is stricter in one point: the Worker ignores a key it does not know, while this
# reader refuses it. The article's text must never leave the analysis, and an extra
# key is how it would.

# pyright: strict

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import cast

SOURCES = ("qiita", "zenn")
MAX_BODY_BYTES = 10 * 1024 * 1024
MAX_WORDS = 300
PAIR = 2
UTC_TIME = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+)?Z"
)
UNIT_KEYS = {
    "all": re.compile(r"all"),
    "source": re.compile(r"qiita|zenn"),
    "year": re.compile(r"[0-9]{4}"),
    "article": re.compile(r"(qiita|zenn):.+"),
}


class ContractError(Exception):
    """The Worker would refuse this body."""


@dataclass(frozen=True)
class RegisteredArticle:
    """One entry of `articles`."""

    source: str
    source_id: str
    title: str
    url: str
    published_at: datetime


@dataclass(frozen=True)
class Unit:
    """One entry of `units`."""

    type: str
    key: str
    label: str
    article_count: int
    total_tokens: int
    distinct_tokens: int
    words: tuple[tuple[str, int], ...]


@dataclass(frozen=True)
class Results:
    """What the program registered."""

    analyzed_at: datetime
    failed_sources: tuple[str, ...]
    articles: tuple[RegisteredArticle, ...]
    units: tuple[Unit, ...]

    def unit(self, kind: str, key: str) -> Unit:
        """Return the one unit of this kind and key."""
        (found,) = [unit for unit in self.units if (unit.type, unit.key) == (kind, key)]
        return found


def _require(condition: object, message: str) -> None:
    if not condition:
        raise ContractError(message)


def _fields(value: object, where: str, *names: str) -> dict[str, object]:
    _require(isinstance(value, dict), f"{where}: not an object")
    fields = cast("dict[str, object]", value)
    _require(set(fields) == set(names), f"{where}: the keys differ: {sorted(fields)}")
    return fields


def _items(value: object, where: str) -> list[object]:
    _require(isinstance(value, list), f"{where}: not an array")
    return cast("list[object]", value)


def _text(value: object, where: str) -> str:
    if not isinstance(value, str):
        message = f"{where}: not a string"
        raise ContractError(message)
    return value


def _count(value: object, where: str) -> int:
    # JSON's true and false are integers to Python.
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        message = f"{where}: not an integer of 0 or more"
        raise ContractError(message)
    return value


def _moment(value: object, where: str) -> datetime:
    text = _text(value, where)
    _require(UTC_TIME.fullmatch(text), f"{where}: not ISO 8601 in UTC")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        message = f"{where}: no such time"
        raise ContractError(message) from error
    _require(moment.utcoffset() == timedelta(0), f"{where}: not in UTC")
    return moment


def _source(value: object, where: str) -> str:
    source = _text(value, where)
    _require(source in SOURCES, f"{where}: not a source")
    return source


def _article(value: object) -> RegisteredArticle:
    fields = _fields(
        value, "article", "source", "sourceId", "title", "url", "publishedAt"
    )
    url = _text(fields["url"], "article.url")
    _require(url.startswith("https://"), "article.url: not https")
    return RegisteredArticle(
        source=_source(fields["source"], "article.source"),
        source_id=_text(fields["sourceId"], "article.sourceId"),
        title=_text(fields["title"], "article.title"),
        url=url,
        published_at=_moment(fields["publishedAt"], "article.publishedAt"),
    )


def _word(value: object) -> tuple[str, int]:
    pair = _items(value, "word")
    _require(len(pair) == PAIR, "word: not a pair")
    return _text(pair[0], "word"), _count(pair[1], "frequency")


def _unit(value: object) -> Unit:
    fields = _fields(value, "unit", "type", "key", "label", "stats", "words")
    stats = _fields(
        fields["stats"], "stats", "articleCount", "totalTokens", "distinctTokens"
    )
    kind = _text(fields["type"], "unit.type")
    key = _text(fields["key"], "unit.key")
    _require(kind in UNIT_KEYS, "unit.type: unknown")
    _require(UNIT_KEYS[kind].fullmatch(key), "unit.key: does not fit the type")
    words = _items(fields["words"], "unit.words")
    _require(len(words) <= MAX_WORDS, f"unit.words: {len(words)} words")
    return Unit(
        type=kind,
        key=key,
        label=_text(fields["label"], "unit.label"),
        article_count=_count(stats["articleCount"], "stats.articleCount"),
        total_tokens=_count(stats["totalTokens"], "stats.totalTokens"),
        distinct_tokens=_count(stats["distinctTokens"], "stats.distinctTokens"),
        words=tuple(_word(word) for word in words),
    )


def _source_of(unit: Unit) -> str | None:
    if unit.type in ("source", "article"):
        return unit.key.partition(":")[0]
    return None


def read_results(body: bytes, run_id: int) -> Results:
    """Return the registered results, or raise ContractError."""
    _require(len(body) <= MAX_BODY_BYTES, "body: larger than 10 MB")
    try:
        payload: object = json.loads(body.decode("utf-8"))
    except ValueError as error:
        message = "body: not JSON in UTF-8"
        raise ContractError(message) from error
    fields = _fields(
        payload, "body", "runId", "analyzedAt", "failedSources", "articles", "units"
    )
    _require(
        _count(fields["runId"], "runId") == run_id, "runId: not the run in progress"
    )
    results = Results(
        analyzed_at=_moment(fields["analyzedAt"], "analyzedAt"),
        failed_sources=tuple(
            _source(source, "failedSources")
            for source in _items(fields["failedSources"], "failedSources")
        ),
        articles=tuple(
            _article(article) for article in _items(fields["articles"], "articles")
        ),
        units=tuple(_unit(unit) for unit in _items(fields["units"], "units")),
    )
    articles = [(article.source, article.source_id) for article in results.articles]
    _require(len(set(articles)) == len(articles), "articles: one appears twice")
    units = [(unit.type, unit.key) for unit in results.units]
    _require(len(set(units)) == len(units), "units: one appears twice")
    failed = set(results.failed_sources)
    _require(
        failed.isdisjoint(source for source, _ in articles),
        "articles: one belongs to a failed source",
    )
    _require(
        failed.isdisjoint(_source_of(unit) for unit in results.units),
        "units: one belongs to a failed source",
    )
    return results
