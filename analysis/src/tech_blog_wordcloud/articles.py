"""Fetch the owner's articles from Qiita and Zenn (docs/design.md 4.1)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

import httpx

from tech_blog_wordcloud.article_model import Accounts, Article, Fetched
from tech_blog_wordcloud.media_http import USER_AGENT, PacedClient
from tech_blog_wordcloud.media_json import MediaFailedError
from tech_blog_wordcloud.qiita import SOURCE as QIITA
from tech_blog_wordcloud.qiita import fetch_qiita
from tech_blog_wordcloud.zenn import SOURCE as ZENN
from tech_blog_wordcloud.zenn import fetch_zenn

__all__ = ["Accounts", "Article", "Fetched", "fetch_articles"]

_LOG = logging.getLogger(__name__)

type _FetchMedium = Callable[[PacedClient, str], Awaitable[list[Article]]]


async def fetch_articles(
    accounts: Accounts, *, transport: httpx.AsyncBaseTransport | None = None
) -> Fetched:
    """Fetch every public article of the accounts."""
    media: list[tuple[str, _FetchMedium, str]] = [
        (QIITA, fetch_qiita, accounts.qiita_user_id),
        (ZENN, fetch_zenn, accounts.zenn_username),
    ]
    # The client's own limits apply to each wait on its own, so none is set: the limit
    # of one whole request is kept by PacedClient.
    async with (
        httpx.AsyncClient(
            transport=transport,
            headers={"User-Agent": USER_AGENT},
            timeout=httpx.Timeout(None),
        ) as client,
        asyncio.TaskGroup() as group,
    ):
        tasks = [
            (
                name,
                group.create_task(
                    _fetch_medium(name, PacedClient(client), fetch, account)
                ),
            )
            for name, fetch, account in media
            if account
        ]
    articles: list[Article] = []
    failed: list[str] = []
    for name, task in tasks:
        fetched = task.result()
        if fetched is None:
            failed.append(name)
        else:
            articles.extend(fetched)
    return Fetched(tuple(articles), tuple(failed))


async def _fetch_medium(
    name: str, client: PacedClient, fetch: _FetchMedium, account: str
) -> list[Article] | None:
    """Return the articles of a medium, or None when the medium failed."""
    try:
        return await fetch(client, account)
    except MediaFailedError as error:
        # The Actions log is the only place where a changed API shows up. Only the
        # reason and the address are written, never what the medium answered.
        _LOG.warning("%s failed: %s (%s)", name, error, client.last_url)
        return None
