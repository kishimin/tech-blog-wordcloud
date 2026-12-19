"""The body of `PUT /api/internal/results` (docs/api-design.md)."""

import json
from datetime import UTC, datetime, timedelta, timezone

from tech_blog_wordcloud.aggregate import Unit
from tech_blog_wordcloud.article_model import Article
from tech_blog_wordcloud.registration import registration_body

JST = timezone(timedelta(hours=9))


def _article(source: str, source_id: str, published_at: datetime) -> Article:
    return Article(
        source=source,
        source_id=source_id,
        title=f"題 {source_id}",
        url=f"https://example.com/{source_id}",
        published_at=published_at,
        html="<p>本文は送らない</p>",
    )


def test_the_body_has_the_keys_of_the_contract_and_nothing_else() -> None:
    """The text of an article is never part of it."""
    body = registration_body(
        run_id=12,
        analyzed_at=datetime(2026, 12, 17, 21, 3, 12, tzinfo=UTC),
        failed_sources=("zenn",),
        articles=[_article("qiita", "abc", datetime(2025, 4, 1, 9, 0, tzinfo=JST))],
        units=[Unit("all", "all", "全記事", 1, 10, 8, (("語", 3),))],
    )

    assert body == {
        "runId": 12,
        "analyzedAt": "2026-12-17T21:03:12Z",
        "failedSources": ["zenn"],
        "articles": [
            {
                "source": "qiita",
                "sourceId": "abc",
                "title": "題 abc",
                "url": "https://example.com/abc",
                "publishedAt": "2025-04-01T00:00:00.000Z",
            }
        ],
        "units": [
            {
                "type": "all",
                "key": "all",
                "label": "全記事",
                "stats": {"articleCount": 1, "totalTokens": 10, "distinctTokens": 8},
                "words": [["語", 3]],
            }
        ],
    }
    assert "本文は送らない" not in json.dumps(body, ensure_ascii=False)


def test_the_times_are_in_utc_whatever_the_zone_they_were_given_in() -> None:
    """The time of the analysis is in whole seconds, and an article's has milliseconds."""
    body = registration_body(
        run_id=1,
        analyzed_at=datetime(2026, 12, 18, 6, 3, 12, 987654, tzinfo=JST),
        failed_sources=(),
        articles=[
            _article("zenn", "z", datetime(2025, 4, 1, 9, 0, 0, 250000, tzinfo=JST))
        ],
        units=[],
    )

    assert body["analyzedAt"] == "2026-12-17T21:03:12Z"
    assert body["articles"] == [
        {
            "source": "zenn",
            "sourceId": "z",
            "title": "題 z",
            "url": "https://example.com/z",
            "publishedAt": "2025-04-01T00:00:00.250Z",
        }
    ]


def test_the_articles_are_ordered_by_medium_and_id_whatever_the_input_order() -> None:
    """The same articles always make the same body."""
    moment = datetime(2025, 4, 1, tzinfo=UTC)
    articles = [
        _article("zenn", "a", moment),
        _article("qiita", "b", moment),
        _article("qiita", "a", moment),
    ]

    body = registration_body(
        run_id=1,
        analyzed_at=moment,
        failed_sources=(),
        articles=articles,
        units=[],
    )

    assert body["articles"] == [
        {
            "source": source,
            "sourceId": source_id,
            "title": f"題 {source_id}",
            "url": f"https://example.com/{source_id}",
            "publishedAt": "2025-04-01T00:00:00.000Z",
        }
        for source, source_id in [("qiita", "a"), ("qiita", "b"), ("zenn", "a")]
    ]


def test_nothing_to_register_is_a_body_of_empty_lists() -> None:
    """Every list is present, as the contract wants, even when empty."""
    body = registration_body(
        run_id=3,
        analyzed_at=datetime(2026, 1, 1, tzinfo=UTC),
        failed_sources=(),
        articles=[],
        units=[],
    )

    assert body["failedSources"] == []
    assert body["articles"] == []
    assert body["units"] == []
