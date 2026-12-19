"""Fetch the public articles of a Qiita user (docs/design.md 4.1)."""

from tech_blog_wordcloud.article_model import Article
from tech_blog_wordcloud.media_http import PacedClient, path_segment
from tech_blog_wordcloud.media_json import (
    JsonObject,
    as_array,
    as_object,
    flag_of,
    moment_of,
    text_of,
)

SOURCE = "qiita"
_PAGE_SIZE = 100


async def fetch_qiita(client: PacedClient, user_id: str) -> list[Article]:
    """Return every public article, following the pages to the last."""
    url = f"https://qiita.com/api/v2/users/{path_segment(user_id)}/items"
    articles: dict[str, Article] = {}
    page = 1
    while True:
        items = as_array(
            await client.get_json(url, {"page": str(page), "per_page": str(_PAGE_SIZE)})
        )
        for item in items:
            fields = as_object(item)
            article = _article_of(fields)
            if not flag_of(fields, "private"):
                articles.setdefault(article.source_id, article)
        if len(items) < _PAGE_SIZE:
            return list(articles.values())
        page += 1


def _article_of(fields: JsonObject) -> Article:
    return Article(
        source=SOURCE,
        source_id=text_of(fields, "id"),
        title=text_of(fields, "title"),
        url=text_of(fields, "url"),
        published_at=moment_of(fields, "created_at"),
        html=text_of(fields, "rendered_body"),
    )
