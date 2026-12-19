"""Fetch the owner's articles from Qiita and Zenn (docs/design.md 4.1)."""

import httpx

from tech_blog_wordcloud.article_model import Accounts, Article, Fetched
from tech_blog_wordcloud.media_http import USER_AGENT
from tech_blog_wordcloud.media_json import MediaFailedError
from tech_blog_wordcloud.qiita import SOURCE as QIITA
from tech_blog_wordcloud.qiita import fetch_qiita
from tech_blog_wordcloud.zenn import SOURCE as ZENN
from tech_blog_wordcloud.zenn import fetch_zenn

__all__ = ["Accounts", "Article", "Fetched", "fetch_articles"]


async def fetch_articles(
    accounts: Accounts, *, transport: httpx.AsyncBaseTransport | None = None
) -> Fetched:
    """Fetch every public article of the accounts."""
    articles: list[Article] = []
    failed: list[str] = []
    async with httpx.AsyncClient(
        transport=transport, headers={"User-Agent": USER_AGENT}
    ) as client:
        if accounts.qiita_user_id:
            try:
                articles.extend(await fetch_qiita(client, accounts.qiita_user_id))
            except MediaFailedError:
                failed.append(QIITA)
        if accounts.zenn_username:
            try:
                articles.extend(await fetch_zenn(client, accounts.zenn_username))
            except MediaFailedError:
                failed.append(ZENN)
    return Fetched(tuple(articles), tuple(failed))
