"""The body of `PUT /api/internal/results` (docs/api-design.md)."""

from collections.abc import Sequence
from datetime import UTC, datetime

from tech_blog_wordcloud.aggregate import Unit
from tech_blog_wordcloud.article_model import Article


def registration_body(
    *,
    run_id: int,
    analyzed_at: datetime,
    failed_sources: Sequence[str],
    articles: Sequence[Article],
    units: Sequence[Unit],
) -> dict[str, object]:
    """Return what the Worker is sent: the metadata of the articles and the units.

    The text of an article is not part of it, and neither is its HTML.
    """
    ordered = sorted(articles, key=lambda article: (article.source, article.source_id))
    return {
        "runId": run_id,
        "analyzedAt": analyzed_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "failedSources": list(failed_sources),
        "articles": [_article_body(article) for article in ordered],
        "units": [_unit_body(unit) for unit in units],
    }


def _article_body(article: Article) -> dict[str, object]:
    published_at = article.published_at.astimezone(UTC)
    return {
        "source": article.source,
        "sourceId": article.source_id,
        "title": article.title,
        "url": article.url,
        "publishedAt": published_at.isoformat(timespec="milliseconds").replace(
            "+00:00", "Z"
        ),
    }


def _unit_body(unit: Unit) -> dict[str, object]:
    return {
        "type": unit.type,
        "key": unit.key,
        "label": unit.label,
        "stats": {
            "articleCount": unit.article_count,
            "totalTokens": unit.total_tokens,
            "distinctTokens": unit.distinct_tokens,
        },
        "words": [[word, frequency] for word, frequency in unit.words],
    }
