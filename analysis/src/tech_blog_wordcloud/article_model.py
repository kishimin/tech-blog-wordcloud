"""The values of fetching: whose articles, the articles, and what came back."""

from dataclasses import dataclass
from datetime import datetime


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
