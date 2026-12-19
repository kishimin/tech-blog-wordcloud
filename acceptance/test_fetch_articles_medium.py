"""Acceptance test for Issue #4: fetching the articles and extracting their text."""

# What is observed
# ----------------
# The entry points docs/design.md 4.1 and 4.2 define, and nothing behind them:
# `tech_blog_wordcloud.articles` (Accounts, Article, Fetched, fetch_articles) and
# `tech_blog_wordcloud.text.extract_text`. Qiita and Zenn are replaced at the httpx
# transport (article_media_stub.py), so no test opens a connection, and time is the
# event loop's clock, which is moved instead of waited for (fast_forward_loop.py).
#
# Each test is named after the criterion it proves, ac1 to ac8 in the order of the
# issue. Results are compared without regard to the order of the articles, which no
# criterion fixes.
#
# Every test that expects something to be missing also expects the rest to be there,
# so a program that returns nothing cannot pass it.
#
# Why the entry points are imported inside the tests
# --------------------------------------------------
# One failing import at the top would stop the collection and hide which criteria
# are unmet. The types are imported for the type checker, which therefore still
# compares what the tests read with what the program declares.
#
# Why this is Medium
# ------------------
# docs/design.md 7.3 puts tests against a stubbed HTTP service there.

# pyright: strict

from __future__ import annotations

from datetime import UTC, datetime
from importlib import import_module
from itertools import pairwise
from typing import TYPE_CHECKING

import pytest

from acceptance.article_html_samples import (
    DOLLARS,
    NEIGHBOURS,
    NOT_PROSE,
    PROSE,
    Sample,
)
from acceptance.article_media_stub import (
    QIITA,
    QIITA_FIRST_PAGE,
    QIITA_ITEMS,
    QIITA_LATER_PAGE,
    QIITA_PAGE_SIZE,
    QIITA_USER_ID,
    ZENN,
    ZENN_FIRST_PAGE,
    ZENN_LATER_PAGE,
    ZENN_ONE_ARTICLE,
    ZENN_PAGE_SIZES,
    ZENN_USERNAME,
    MediaStub,
    PublishedArticle,
    Reply,
    answer_after,
    answer_in_pieces,
    answer_unexpected_shape,
    answer_with_status,
    refuse_connection,
)
from acceptance.fast_forward_loop import run_fast_forward

if TYPE_CHECKING:
    from collections.abc import Iterable

    from tech_blog_wordcloud.articles import Article, Fetched

UNSET = ""
USER_AGENT = "tech-blog-wordcloud (+https://github.com/kishimin/tech-blog-wordcloud)"
SHORTEST_INTERVAL = 1.0
# The loop's clock adds floating point numbers.
ROUNDING = 1e-6
TITLE = "休日の過ごし方"

# Every kind of request the design sends, so that a failure is noticed wherever it
# happens, and a medium that fails half-way returns none of its articles.
ENDPOINTS = (
    pytest.param(QIITA, QIITA_FIRST_PAGE, id="qiita-first-page"),
    pytest.param(QIITA, QIITA_LATER_PAGE, id="qiita-later-page"),
    pytest.param(ZENN, ZENN_FIRST_PAGE, id="zenn-first-page"),
    pytest.param(ZENN, ZENN_LATER_PAGE, id="zenn-later-page"),
    pytest.param(ZENN, ZENN_ONE_ARTICLE, id="zenn-one-article"),
)


# --- helpers


def _fetch(
    media: MediaStub,
    *,
    qiita_user_id: str = QIITA_USER_ID,
    zenn_username: str = ZENN_USERNAME,
) -> Fetched:
    """Fetch from the stubbed media, and fail if anything else was requested."""
    articles = import_module("tech_blog_wordcloud.articles")
    accounts = articles.Accounts(
        qiita_user_id=qiita_user_id, zenn_username=zenn_username
    )
    fetched: Fetched = run_fast_forward(
        articles.fetch_articles(accounts, transport=media)
    )
    assert media.unexpected == []
    return fetched


def _extract(sample: Sample) -> str:
    """Extract the text of an article that has the sample as its body."""
    articles = import_module("tech_blog_wordcloud.articles")
    text = import_module("tech_blog_wordcloud.text")
    article: Article = articles.Article(
        source=sample.source,
        source_id="sample",
        title=TITLE,
        url="https://example.com/sample",
        published_at=datetime(2026, 4, 1, tzinfo=UTC),
        html=sample.html,
    )
    extracted: str = text.extract_text(article)
    return extracted


def _by_id(articles: Iterable[PublishedArticle]) -> list[PublishedArticle]:
    return sorted(articles, key=lambda article: (article.source, article.source_id))


def _returned(fetched: Fetched) -> list[PublishedArticle]:
    """Return the fetched articles in the form the stub publishes them."""
    return _by_id(
        PublishedArticle(
            source=article.source,
            source_id=article.source_id,
            title=article.title,
            url=article.url,
            published_at=article.published_at,
            html=article.html,
        )
        for article in fetched.articles
    )


def _other(source: str) -> str:
    return ZENN if source == QIITA else QIITA


def _sample_name(sample: Sample) -> str:
    return sample.name


def _missing(sample: Sample, text: str) -> list[str]:
    return [sentence for sentence in sample.kept if sentence not in text]


# --- AC 1 to 3: which articles are fetched


def test_ac1_every_public_qiita_article_is_fetched_across_all_pages() -> None:
    """All public articles of three pages arrive whole, and no private one."""
    media = MediaStub()
    public = _by_id(media.public[QIITA])
    assert QIITA_PAGE_SIZE < len(public) < QIITA_ITEMS

    fetched = _fetch(media, zenn_username=UNSET)

    assert _returned(fetched) == public
    assert fetched.failed_sources == ()


def test_ac2_every_zenn_article_is_fetched_with_its_body_until_no_next_page() -> None:
    """The articles of every page of the list arrive, each with its own body."""
    media = MediaStub()
    public = _by_id(media.public[ZENN])
    assert len(public) == sum(ZENN_PAGE_SIZES)

    fetched = _fetch(media, qiita_user_id=UNSET)

    assert _returned(fetched) == public
    assert fetched.failed_sources == ()


@pytest.mark.parametrize("unset", [QIITA, ZENN])
def test_ac3_a_medium_without_an_account_is_not_requested(unset: str) -> None:
    """Only the other medium is asked, and the unset one is not a failure."""
    media = MediaStub()

    fetched = _fetch(
        media,
        qiita_user_id=UNSET if unset == QIITA else QIITA_USER_ID,
        zenn_username=UNSET if unset == ZENN else ZENN_USERNAME,
    )

    assert {call.source for call in media.calls} == {_other(unset)}
    assert _returned(fetched) == _by_id(media.public[_other(unset)])
    assert fetched.failed_sources == ()


def test_ac3_nothing_is_requested_without_any_account() -> None:
    """With both accounts unset there is no request, article or failure."""
    media = MediaStub()

    fetched = _fetch(media, qiita_user_id=UNSET, zenn_username=UNSET)

    assert media.calls == []
    assert fetched.articles == ()
    assert fetched.failed_sources == ()


# --- AC 4: one medium fails


@pytest.mark.parametrize(("source", "endpoint"), ENDPOINTS)
@pytest.mark.parametrize(
    "failure",
    [
        pytest.param(refuse_connection, id="no-connection"),
        pytest.param(answer_with_status(202), id="status-202"),
        pytest.param(answer_with_status(302), id="status-302"),
        pytest.param(answer_with_status(404), id="status-404"),
        pytest.param(answer_with_status(503), id="status-503"),
        pytest.param(answer_unexpected_shape, id="unexpected-json-shape"),
        pytest.param(answer_after(31), id="silent-for-31-seconds"),
        # Neither the silence nor the body alone takes 30 seconds.
        pytest.param(
            answer_in_pieces(silent=10, trickling=21), id="trickling-for-31-seconds"
        ),
    ],
)
def test_ac4_a_failing_medium_is_reported_and_the_other_is_returned(
    source: str, endpoint: str, failure: Reply
) -> None:
    """The failed medium is named and contributes nothing; the other is complete."""
    media = MediaStub({endpoint: failure})

    fetched = _fetch(media)

    assert fetched.failed_sources == (source,)
    assert _returned(fetched) == _by_id(media.public[_other(source)])


@pytest.mark.parametrize("endpoint", [endpoint.values[1] for endpoint in ENDPOINTS])
@pytest.mark.parametrize(
    "slow",
    [
        pytest.param(answer_after(29), id="silent-for-29-seconds"),
        pytest.param(
            answer_in_pieces(silent=10, trickling=19), id="trickling-for-29-seconds"
        ),
    ],
)
def test_ac4_a_response_that_ends_within_30_seconds_is_not_a_failure(
    endpoint: str, slow: Reply
) -> None:
    """A slow response inside the limit is used like any other."""
    media = MediaStub({endpoint: slow})

    fetched = _fetch(media)

    assert fetched.failed_sources == ()
    assert _returned(fetched) == _by_id(media.public[QIITA] + media.public[ZENN])


def test_ac4_both_media_are_reported_when_both_fail() -> None:
    """Two failures are told apart from two media without articles."""
    media = MediaStub(
        {
            QIITA_FIRST_PAGE: answer_with_status(503),
            ZENN_FIRST_PAGE: answer_with_status(503),
        }
    )

    fetched = _fetch(media)

    assert fetched.failed_sources == (QIITA, ZENN)
    assert fetched.articles == ()


# --- AC 5 to 7: the extracted text


@pytest.mark.parametrize("sample", PROSE, ids=_sample_name)
def test_ac5_the_title_and_every_kind_of_sentence_are_extracted(
    sample: Sample,
) -> None:
    """Title, headings, paragraphs, lists, table cells and quotations remain."""
    text = _extract(sample)

    assert text.splitlines()[0] == TITLE
    assert _missing(sample, text) == []


@pytest.mark.parametrize("sample", NOT_PROSE, ids=_sample_name)
def test_ac6_what_is_not_a_sentence_is_left_out(sample: Sample) -> None:
    """Code, URLs, formulas, images and embeds go; the sentences around them stay."""
    text = _extract(sample)

    assert [fragment for fragment in sample.removed if fragment in text] == []
    assert _missing(sample, text) == []


@pytest.mark.parametrize("sample", DOLLARS, ids=_sample_name)
def test_ac6_dollar_signs_that_are_not_formulas_stay(sample: Sample) -> None:
    """Leaving formulas out does not take prices or plain dollar signs along."""
    assert _missing(sample, _extract(sample)) == []


@pytest.mark.parametrize("sample", NEIGHBOURS, ids=_sample_name)
def test_ac7_neighbouring_elements_are_not_joined(sample: Sample) -> None:
    """Each heading, paragraph, item and cell stands on a line of its own."""
    lines = [line.strip() for line in _extract(sample).splitlines()]

    assert [words for words in (TITLE, *sample.kept) if words not in lines] == []


# --- AC 8: manners towards the media


@pytest.mark.parametrize("source", [QIITA, ZENN])
def test_ac8_requests_to_one_medium_start_at_least_one_second_apart(
    source: str,
) -> None:
    """No two requests to the same medium are closer than a second."""
    media = MediaStub()

    fetched = _fetch(media)

    assert _returned(fetched) == _by_id(media.public[QIITA] + media.public[ZENN])
    starts = [call.started_at for call in media.calls if call.source == source]
    intervals = [later - earlier for earlier, later in pairwise(starts)]
    assert intervals
    assert min(intervals) >= SHORTEST_INTERVAL - ROUNDING


def test_ac8_every_request_names_the_project_and_its_repository() -> None:
    """Both media see who is asking, on every request."""
    media = MediaStub()

    _fetch(media)

    assert {(call.source, call.user_agent) for call in media.calls} == {
        (QIITA, USER_AGENT),
        (ZENN, USER_AGENT),
    }
