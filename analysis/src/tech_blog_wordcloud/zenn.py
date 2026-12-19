"""Fetch the articles of a Zenn user (docs/design.md 4.1)."""

import httpx

from tech_blog_wordcloud.article_model import Article
from tech_blog_wordcloud.media_http import get_json, path_segment
from tech_blog_wordcloud.media_json import (
    MediaFailedError,
    array_of,
    as_object,
    moment_of,
    object_of,
    page_of,
    text_of,
)

SOURCE = "zenn"
_ORIGIN = "https://zenn.dev"
_ARTICLES_URL = f"{_ORIGIN}/api/articles"


async def fetch_zenn(client: httpx.AsyncClient, username: str) -> list[Article]:
    """Return every article, following the list to its last page."""
    listed: dict[str, Article] = {}
    page = 1
    while True:
        payload = as_object(
            await get_json(
                client,
                _ARTICLES_URL,
                {"username": username, "order": "latest", "page": str(page)},
            )
        )
        entries = array_of(payload, "articles")
        for entry in entries:
            fields = as_object(entry)
            slug = text_of(fields, "slug")
            listed.setdefault(
                slug,
                Article(
                    source=SOURCE,
                    source_id=slug,
                    title=text_of(fields, "title"),
                    url=_ORIGIN + text_of(fields, "path"),
                    published_at=moment_of(fields, "published_at"),
                    html="",
                ),
            )
        next_page = page_of(payload, "next_page")
        if next_page is None:
            break
        if not entries or next_page <= page:
            message = "the list does not come to an end"
            raise MediaFailedError(message)
        page = next_page
    return [await _with_body(client, article) for article in listed.values()]


async def _with_body(client: httpx.AsyncClient, article: Article) -> Article:
    """Return the article with the body that Zenn has for its slug."""
    answer = as_object(
        await get_json(client, f"{_ARTICLES_URL}/{path_segment(article.source_id)}")
    )
    html = text_of(object_of(answer, "article"), "body_html")
    return Article(
        source=article.source,
        source_id=article.source_id,
        title=article.title,
        url=article.url,
        published_at=article.published_at,
        html=html,
    )
