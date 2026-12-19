"""Fetch the owner's articles from Qiita and Zenn (docs/design.md 4.1)."""

from dataclasses import dataclass
from datetime import datetime

import httpx


@dataclass(frozen=True)
class Accounts:
    """Whose articles to fetch. An empty name means that the medium is not set."""

    qiita_user_id: str
    zenn_username: str


@dataclass(frozen=True)
class Article:
    """One public article as its medium returned it."""

    source: str
    source_id: str
    title: str
    url: str
    published_at: datetime
    html: str


@dataclass(frozen=True)
class Fetched:
    """The articles of the media that answered, and the names of those that failed."""

    articles: tuple[Article, ...]
    failed_sources: tuple[str, ...]


async def fetch_articles(
    accounts: Accounts, *, transport: httpx.AsyncBaseTransport | None = None
) -> Fetched:
    """Fetch every public article of the accounts."""
    raise NotImplementedError
