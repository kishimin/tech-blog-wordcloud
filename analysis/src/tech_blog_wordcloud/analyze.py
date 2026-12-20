"""Count the words of the owner's articles and register the results (design 4.6)."""

import logging
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

import httpx

from tech_blog_wordcloud.aggregate import CountedArticle, aggregate
from tech_blog_wordcloud.analysis_config import AnalysisConfig
from tech_blog_wordcloud.article_model import Accounts, Article
from tech_blog_wordcloud.articles import fetch_articles
from tech_blog_wordcloud.bounded_request import RequestFailedError
from tech_blog_wordcloud.qiita import SOURCE as QIITA
from tech_blog_wordcloud.registration import registration_body
from tech_blog_wordcloud.text import extract_text
from tech_blog_wordcloud.tokenizer import UserDictionaryBuildError, open_tokenizer
from tech_blog_wordcloud.word_counter import count_words
from tech_blog_wordcloud.word_rules import WordRules
from tech_blog_wordcloud.worker_api import WorkerClient
from tech_blog_wordcloud.zenn import SOURCE as ZENN

SUCCESS = 0
FAILURE = 1

_LOG = logging.getLogger(__name__)
# These write the address of every request at INFO, and the address of the issuer
# belongs to the job.
_QUIET_LOGGERS = ("httpx", "httpcore")


async def analyze(
    run_id: int,
    worker_url: str,
    *,
    environ: Mapping[str, str],
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Run the analysis of a run and return the exit code of the command."""
    for name in _QUIET_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    # Neither client has timeouts of its own: the limit of a request covers the whole
    # answer and is kept where the request is sent.
    async with httpx.AsyncClient(
        transport=transport, timeout=httpx.Timeout(None)
    ) as client:
        worker = WorkerClient(client, worker_url, environ)
        try:
            return await _analyze(run_id, worker, transport)
        except (RequestFailedError, UserDictionaryBuildError) as error:
            _LOG.warning("the analysis failed: %s", error)
            return FAILURE


async def _analyze(
    run_id: int, worker: WorkerClient, transport: httpx.AsyncBaseTransport | None
) -> int:
    config = await worker.analysis_config()
    accounts = Accounts(config.qiita_user_id, config.zenn_username)
    asked = _media_asked(accounts)
    if not asked:
        _LOG.info("no account is set, so there is nothing to analyze")
        return SUCCESS
    fetched = await fetch_articles(accounts, transport=transport)
    if len(fetched.failed_sources) == len(asked):
        _LOG.warning("every medium failed: %s", ", ".join(asked))
        return FAILURE
    units = aggregate(_count(fetched.articles, config))
    body = registration_body(
        run_id=run_id,
        analyzed_at=datetime.now(UTC),
        failed_sources=fetched.failed_sources,
        articles=fetched.articles,
        units=units,
    )
    await worker.register(body)
    _LOG.info("registered %d articles in %d units", len(fetched.articles), len(units))
    return SUCCESS


def _media_asked(accounts: Accounts) -> list[str]:
    """Return the media that have an account, which are the ones to fetch."""
    named = ((QIITA, accounts.qiita_user_id), (ZENN, accounts.zenn_username))
    return [medium for medium, account in named if account]


def _count(articles: Sequence[Article], config: AnalysisConfig) -> list[CountedArticle]:
    rules = WordRules(frozenset(config.included_pos), frozenset(config.excluded_words))
    # The build of the dictionary and the counting take seconds and have nothing to
    # run beside them, so they are not moved off the event loop.
    with open_tokenizer(config.user_dictionary) as tokenizer:
        return [
            CountedArticle(
                article, count_words(tokenizer, extract_text(article), rules)
            )
            for article in articles
        ]
