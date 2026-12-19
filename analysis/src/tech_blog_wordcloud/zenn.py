"""Fetch the articles of a Zenn user (docs/design.md 4.1)."""

from dataclasses import dataclass
from datetime import datetime

from tech_blog_wordcloud.article_model import Article
from tech_blog_wordcloud.media_http import PacedClient, path_segment
from tech_blog_wordcloud.media_json import (
    JsonObject,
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


@dataclass(frozen=True)
class _Entry:
    """What the list says about an article, whose body is asked for separately."""

    slug: str
    title: str
    url: str
    published_at: datetime


async def fetch_zenn(client: PacedClient, username: str) -> list[Article]:
    """Return every article, following the list to its last page."""
    entries = await _list_entries(client, username)
    return [await _fetch_article(client, entry) for entry in entries]


async def _list_entries(client: PacedClient, username: str) -> list[_Entry]:
    """Follow the list to its last page, keeping the first entry of each article."""
    entries: dict[str, _Entry] = {}
    page = 1
    while True:
        payload = as_object(
            await client.get_json(
                _ARTICLES_URL,
                {"username": username, "order": "latest", "page": str(page)},
            )
        )
        listed = array_of(payload, "articles")
        for item in listed:
            entry = _entry_of(as_object(item))
            entries.setdefault(entry.slug, entry)
        next_page = page_of(payload, "next_page")
        if next_page is None:
            return list(entries.values())
        if not listed or next_page <= page:
            message = "the list does not come to an end"
            raise MediaFailedError(message)
        page = next_page


def _entry_of(fields: JsonObject) -> _Entry:
    return _Entry(
        slug=text_of(fields, "slug"),
        title=text_of(fields, "title"),
        url=_ORIGIN + text_of(fields, "path"),
        published_at=moment_of(fields, "published_at"),
    )


async def _fetch_article(client: PacedClient, entry: _Entry) -> Article:
    """Return the article with the body that Zenn has for its slug."""
    answer = as_object(
        await client.get_json(f"{_ARTICLES_URL}/{path_segment(entry.slug)}")
    )
    return Article(
        source=SOURCE,
        source_id=entry.slug,
        title=entry.title,
        url=entry.url,
        published_at=entry.published_at,
        html=text_of(object_of(answer, "article"), "body_html"),
    )
