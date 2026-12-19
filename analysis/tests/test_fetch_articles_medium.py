"""Fetch from both media: who is asked, how fast, how long, and what fails."""

import asyncio
import logging
from typing import cast

import httpx
import pytest

from tech_blog_wordcloud.articles import Accounts, Fetched, fetch_articles
from tests.fake_media import (
    QIITA_HOST,
    QIITA_PAGE_SIZE,
    QIITA_USER,
    ZENN_HOST,
    ZENN_USER,
    FakeMedia,
    Reply,
    broken_body_reply,
    bytes_reply,
    failing_reply,
    fetch,
    json_reply,
    qiita_item,
    qiita_items_url,
    serve_qiita,
    serve_zenn,
    slow_reply,
    zenn_body,
    zenn_entry,
    zenn_list_url,
)
from tests.fast_forward_clock import START, run_fast_forward

# The loop's clock adds floating point numbers.
ROUNDING = 1e-6
QIITA_FIRST_PAGE = {"page": "1", "per_page": "100"}
ZENN_FIRST_PAGE = {"username": ZENN_USER, "order": "latest", "page": "1"}


def _full_page(page: int) -> list[dict[str, object]]:
    return [qiita_item(f"p{page}-{number}") for number in range(QIITA_PAGE_SIZE)]


def _fetch_timed(
    media: FakeMedia, *, qiita: str = QIITA_USER, zenn: str = ZENN_USER
) -> tuple[Fetched, float]:
    """Fetch both accounts, and tell how long the loop's clock ran meanwhile."""

    async def run() -> tuple[Fetched, float]:
        started = asyncio.get_running_loop().time()
        fetched = await fetch_articles(
            Accounts(qiita_user_id=qiita, zenn_username=zenn), transport=media
        )
        return fetched, asyncio.get_running_loop().time() - started

    return run_fast_forward(run())


def _leaves(error: BaseException) -> list[BaseException]:
    """Return the errors inside a group of errors, or the error itself."""
    if isinstance(error, BaseExceptionGroup):
        group = cast("BaseExceptionGroup[BaseException]", error)
        return [leaf for inner in group.exceptions for leaf in _leaves(inner)]
    return [error]


def _serve_both(media: FakeMedia) -> None:
    serve_qiita(media, [qiita_item("q1")])
    serve_zenn(media, [zenn_entry("z1")])


# --- which media are asked


def test_nothing_is_requested_when_no_account_is_set() -> None:
    """Without an account there is no request, no article and no failure."""
    media = FakeMedia()

    fetched = fetch(media)

    assert media.seen == []
    assert fetched == Fetched(articles=(), failed_sources=())


def test_only_zenn_is_asked_without_a_qiita_user() -> None:
    """The medium that is not set is not asked and is not a failure."""
    media = FakeMedia()
    _serve_both(media)

    fetched = fetch(media, zenn_username=ZENN_USER)

    assert {seen.host for seen in media.seen} == {ZENN_HOST}
    assert [article.source_id for article in fetched.articles] == ["z1"]
    assert fetched.failed_sources == ()


def test_only_qiita_is_asked_without_a_zenn_user() -> None:
    """The medium that is not set is not asked and is not a failure."""
    media = FakeMedia()
    _serve_both(media)

    fetched = fetch(media, qiita_user_id=QIITA_USER)

    assert {seen.host for seen in media.seen} == {QIITA_HOST}
    assert [article.source_id for article in fetched.articles] == ["q1"]
    assert fetched.failed_sources == ()


def test_the_articles_of_qiita_come_before_those_of_zenn() -> None:
    """The order of the articles does not depend on which medium answers first."""
    media = FakeMedia()
    _serve_both(media)
    media.answer(
        qiita_items_url(), slow_reply([qiita_item("q1")], silent=5), **QIITA_FIRST_PAGE
    )

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [article.source for article in fetched.articles] == ["qiita", "zenn"]
    assert fetched.failed_sources == ()


# --- one medium fails


def _fail_qiita(media: FakeMedia, reply: Reply) -> None:
    media.answer(qiita_items_url(), reply, **QIITA_FIRST_PAGE)


def _fail_zenn(media: FakeMedia, reply: Reply) -> None:
    media.answer(zenn_list_url(), reply, **ZENN_FIRST_PAGE)


def test_the_other_medium_is_returned_when_qiita_fails() -> None:
    """Zenn's article stays, and only Qiita is named."""
    media = FakeMedia()
    _serve_both(media)
    _fail_qiita(media, json_reply([], 503))

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [article.source_id for article in fetched.articles] == ["z1"]
    assert fetched.failed_sources == ("qiita",)


def test_the_other_medium_is_returned_when_zenn_fails() -> None:
    """Qiita's article stays, and only Zenn is named."""
    media = FakeMedia()
    _serve_both(media)
    _fail_zenn(media, json_reply({}, 503))

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [article.source_id for article in fetched.articles] == ["q1"]
    assert fetched.failed_sources == ("zenn",)


@pytest.mark.parametrize(
    "error",
    [
        httpx.ReadError("connection reset"),
        httpx.RemoteProtocolError("server disconnected"),
        httpx.DecodingError("bad gzip"),
    ],
    ids=["read-error", "remote-protocol-error", "decoding-error"],
)
def test_a_network_error_other_than_a_refusal_fails_only_its_medium(
    error: httpx.RequestError,
) -> None:
    """The other medium keeps its articles, whatever way the connection broke."""
    media = FakeMedia()
    _serve_both(media)
    _fail_qiita(media, failing_reply(error))

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [article.source_id for article in fetched.articles] == ["z1"]
    assert fetched.failed_sources == ("qiita",)


def test_a_connection_lost_in_the_middle_of_a_body_fails_only_its_medium() -> None:
    """The body arrives in part and the medium fails; Zenn is not lost."""
    media = FakeMedia()
    _serve_both(media)
    _fail_qiita(media, broken_body_reply(httpx.ReadError("connection reset")))

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [article.source_id for article in fetched.articles] == ["z1"]
    assert fetched.failed_sources == ("qiita",)


def test_both_media_are_named_in_the_same_order_when_both_fail() -> None:
    """Qiita comes first even when Zenn fails first."""
    media = FakeMedia()
    _serve_both(media)
    _fail_qiita(media, slow_reply([], silent=1e9))
    _fail_zenn(media, json_reply({}, 500))

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert fetched == Fetched(articles=(), failed_sources=("qiita", "zenn"))


def test_the_failure_of_the_one_does_not_stop_the_requests_of_the_other() -> None:
    """Zenn is read to its end although Qiita failed at once."""
    media = FakeMedia()
    serve_qiita(media, [qiita_item("q1")])
    serve_zenn(media, [zenn_entry("z1")], [zenn_entry("z2")], [zenn_entry("z3")])
    _fail_qiita(media, json_reply({}, 500))

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [article.source_id for article in fetched.articles] == ["z1", "z2", "z3"]
    assert fetched.failed_sources == ("qiita",)


# --- the reason of a failure is logged

_LOGGER = "tech_blog_wordcloud.articles"
_QIITA_FIRST_URL = f"{qiita_items_url()}?page=1&per_page=100"


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.name == _LOGGER and record.levelno == logging.WARNING
    ]


def test_a_failed_medium_is_logged_with_its_name_the_reason_and_the_address(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The log tells which medium failed, why, and which request it was."""
    media = FakeMedia()
    _serve_both(media)
    _fail_qiita(media, json_reply([], 503))

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert _warnings(caplog) == [
        f"qiita failed: unexpected status 503 ({_QIITA_FIRST_URL})"
    ]


def test_the_log_names_the_article_whose_body_failed(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A body that cannot be read is told apart from the list by its address."""
    media = FakeMedia()
    serve_zenn(media, [zenn_entry("a")], [zenn_entry("b")])
    media.answer(f"{zenn_list_url()}/b", json_reply({}, 404))

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        fetch(media, zenn_username=ZENN_USER)

    assert _warnings(caplog) == [
        f"zenn failed: unexpected status 404 ({zenn_list_url()}/b)"
    ]


def test_the_log_tells_a_changed_shape_from_a_failed_request(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The reason of a shape that differs from the design is logged as it is."""
    media = FakeMedia()
    _fail_qiita(media, json_reply({"items": []}))

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        fetch(media, qiita_user_id=QIITA_USER)

    assert _warnings(caplog) == [
        f"qiita failed: an array was expected ({_QIITA_FIRST_URL})"
    ]


def test_the_log_of_a_failed_request_says_what_went_wrong(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A connection that was refused is told apart from a status."""
    media = FakeMedia()
    _fail_qiita(media, failing_reply(httpx.ConnectError("refused")))

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        fetch(media, qiita_user_id=QIITA_USER)

    [message] = _warnings(caplog)
    assert message.startswith("qiita failed: the request failed: ConnectError")
    assert message.endswith(f"({_QIITA_FIRST_URL})")


def test_each_failed_medium_is_logged_once(caplog: pytest.LogCaptureFixture) -> None:
    """Two failures give two lines, Qiita first."""
    media = FakeMedia()
    _serve_both(media)
    _fail_qiita(media, json_reply({}, 500))
    _fail_zenn(media, json_reply({}, 500))

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [message.split(" ")[0] for message in _warnings(caplog)] == [
        "qiita",
        "zenn",
    ]


def test_the_log_does_not_hold_what_the_medium_answered(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The body of an answer is not copied into the log."""
    media = FakeMedia()
    _fail_qiita(media, bytes_reply(b"stray-answer-body", 500))

    with caplog.at_level(logging.DEBUG):
        fetch(media, qiita_user_id=QIITA_USER)

    assert "stray-answer-body" not in caplog.text


def test_nothing_is_logged_when_every_medium_answers(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A medium that is not set or that answers is not a warning."""
    media = FakeMedia()
    _serve_both(media)

    with caplog.at_level(logging.WARNING, logger=_LOGGER):
        fetch(media, qiita_user_id=QIITA_USER)

    assert _warnings(caplog) == []


# --- a bug is not a failure of a medium


@pytest.mark.parametrize(
    "bug",
    [
        pytest.param(RuntimeError("bug"), id="runtime-error"),
        pytest.param(ValueError("bug"), id="value-error"),
        pytest.param(KeyError("bug"), id="key-error"),
        pytest.param(AssertionError("bug"), id="assertion-error"),
        pytest.param(OSError("bug"), id="os-error"),
    ],
)
@pytest.mark.parametrize("broken", ["qiita", "zenn"])
def test_an_error_that_is_not_a_failure_of_a_medium_reaches_the_caller(
    bug: Exception, broken: str
) -> None:
    """Only the failures of the contract are turned into a named medium."""
    media = FakeMedia()
    _serve_both(media)
    if broken == "qiita":
        _fail_qiita(media, failing_reply(bug))
    else:
        _fail_zenn(media, failing_reply(bug))

    with pytest.raises(Exception, match=r".*") as raised:
        fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert _leaves(raised.value) == [bug]


def test_a_request_the_stand_in_does_not_know_reaches_the_caller() -> None:
    """The stand-in's own complaint about an unexpected request is not swallowed."""
    media = FakeMedia()

    with pytest.raises(Exception, match=r".*") as raised:
        fetch(media, qiita_user_id=QIITA_USER)

    [leaf] = _leaves(raised.value)
    assert isinstance(leaf, AssertionError)


# --- the media are fetched side by side


def test_the_media_are_fetched_at_the_same_time() -> None:
    """Two media that need five seconds each are done after five seconds."""
    media = FakeMedia()
    _serve_both(media)
    media.answer(
        qiita_items_url(), slow_reply([qiita_item("q1")], silent=5), **QIITA_FIRST_PAGE
    )
    media.answer(
        zenn_list_url(),
        slow_reply({"articles": [], "next_page": None}, silent=5),
        **ZENN_FIRST_PAGE,
    )

    fetched, elapsed = _fetch_timed(media)

    assert [article.source_id for article in fetched.articles] == ["q1"]
    assert elapsed == pytest.approx(5, abs=ROUNDING)
    assert [seen.started_at for seen in media.seen] == [START, START]


# --- the interval between requests to one medium


def _starts(media: FakeMedia, host: str) -> list[float]:
    return [seen.started_at - START for seen in media.requests_to(host)]


def test_the_first_request_is_not_delayed() -> None:
    """There is nothing to wait for before the first request of a medium."""
    media = FakeMedia()
    serve_qiita(media, [qiita_item("q1")])

    _, elapsed = _fetch_timed(media, zenn="")

    assert _starts(media, QIITA_HOST) == [0]
    assert elapsed == 0


def test_requests_to_one_medium_start_exactly_a_second_apart() -> None:
    """Pages of Qiita, and the list and bodies of Zenn, each wait for the second."""
    media = FakeMedia()
    serve_qiita(media, _full_page(1), _full_page(2), [qiita_item("last")])
    serve_zenn(media, [zenn_entry("a"), zenn_entry("b")], [zenn_entry("c")])

    fetched, elapsed = _fetch_timed(media)

    assert fetched.failed_sources == ()
    assert _starts(media, QIITA_HOST) == pytest.approx([0, 1, 2], abs=ROUNDING)
    assert _starts(media, ZENN_HOST) == pytest.approx([0, 1, 2, 3, 4], abs=ROUNDING)
    assert elapsed == pytest.approx(4, abs=ROUNDING)


def test_the_interval_runs_from_the_start_of_a_request_not_from_its_end() -> None:
    """An answer that took part of the second leaves only the rest to wait."""
    media = FakeMedia()
    serve_qiita(media, _full_page(1), _full_page(2), [])
    for page in (1, 2):
        media.answer(
            qiita_items_url(),
            slow_reply(_full_page(page), silent=0.4),
            page=str(page),
            per_page="100",
        )

    _fetch_timed(media, zenn="")

    assert _starts(media, QIITA_HOST) == pytest.approx([0, 1, 2], abs=ROUNDING)


def test_a_request_follows_at_once_after_an_answer_longer_than_the_interval() -> None:
    """There is no second wait on top of a slow answer."""
    media = FakeMedia()
    serve_qiita(media, _full_page(1), [])
    media.answer(
        qiita_items_url(),
        slow_reply(_full_page(1), silent=3),
        page="1",
        per_page="100",
    )

    _fetch_timed(media, zenn="")

    assert _starts(media, QIITA_HOST) == pytest.approx([0, 3], abs=ROUNDING)


def test_the_two_media_keep_their_own_intervals() -> None:
    """A request to one medium does not hold back the other."""
    media = FakeMedia()
    serve_qiita(media, _full_page(1), [])
    serve_zenn(media, [zenn_entry("a")])

    _fetch_timed(media)

    assert _starts(media, QIITA_HOST) == pytest.approx([0, 1], abs=ROUNDING)
    assert _starts(media, ZENN_HOST) == pytest.approx([0, 1], abs=ROUNDING)


# --- the limit of 30 seconds for one request

QIITA_LIST = "qiita-list"
ZENN_BODY = "zenn-body"
_ENDPOINTS = [QIITA_LIST, ZENN_BODY]
# Seconds of silence before the answer, and seconds the body then trickles in.
_WITHIN_THE_LIMIT = [
    pytest.param(29.9, 0, id="silent-for-29.9-seconds"),
    pytest.param(10, 19, id="silent-then-trickling-for-29-seconds"),
    pytest.param(0, 29, id="trickling-for-29-seconds"),
]
_BEYOND_THE_LIMIT = [
    pytest.param(30.1, 0, id="silent-for-30.1-seconds"),
    pytest.param(10, 21, id="silent-then-trickling-for-31-seconds"),
    pytest.param(0, 31, id="trickling-for-31-seconds"),
    pytest.param(1e9, 0, id="silent-for-ever"),
]


def _answer_slowly(
    media: FakeMedia, endpoint: str, *, silent: float, trickling: int
) -> None:
    if endpoint == QIITA_LIST:
        media.answer(
            qiita_items_url(),
            slow_reply([qiita_item("q1")], silent=silent, trickling=trickling),
            **QIITA_FIRST_PAGE,
        )
    else:
        media.answer(
            f"{zenn_list_url()}/z1",
            slow_reply(zenn_body("<p>本文</p>"), silent=silent, trickling=trickling),
        )


@pytest.mark.parametrize("endpoint", _ENDPOINTS)
@pytest.mark.parametrize(("silent", "trickling"), _WITHIN_THE_LIMIT)
def test_an_answer_that_ends_within_30_seconds_is_used(
    endpoint: str, silent: float, trickling: int
) -> None:
    """The limit is on the whole answer, and httpx's own limits do not cut in."""
    media = FakeMedia()
    _serve_both(media)
    _answer_slowly(media, endpoint, silent=silent, trickling=trickling)

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    assert [article.source_id for article in fetched.articles] == ["q1", "z1"]
    assert fetched.failed_sources == ()


@pytest.mark.parametrize("endpoint", _ENDPOINTS)
@pytest.mark.parametrize(("silent", "trickling"), _BEYOND_THE_LIMIT)
def test_an_answer_that_does_not_end_within_30_seconds_fails_its_medium(
    endpoint: str, silent: float, trickling: int
) -> None:
    """The slow medium is named, and the other one is returned."""
    media = FakeMedia()
    _serve_both(media)
    _answer_slowly(media, endpoint, silent=silent, trickling=trickling)

    fetched = fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    if endpoint == QIITA_LIST:
        assert [article.source_id for article in fetched.articles] == ["z1"]
        assert fetched.failed_sources == ("qiita",)
    else:
        assert [article.source_id for article in fetched.articles] == ["q1"]
        assert fetched.failed_sources == ("zenn",)


def test_no_limit_of_the_client_cuts_a_request_off_before_30_seconds() -> None:
    """Connecting, reading, writing and waiting for a connection are all left free."""
    media = FakeMedia()
    _serve_both(media)

    fetch(media, qiita_user_id=QIITA_USER, zenn_username=ZENN_USER)

    limits = {
        (seen.host, name): limit
        for seen in media.seen
        for name, limit in seen.timeouts.items()
    }
    assert {name for _host, name in limits} == {"connect", "read", "write", "pool"}
    assert all(limit is None or limit >= 30 for limit in limits.values())


def test_every_request_has_its_own_30_seconds() -> None:
    """Three answers of 29.9 seconds each are no reason to stop at 30 in all."""
    media = FakeMedia()
    serve_qiita(media, _full_page(1), _full_page(2), [qiita_item("last")])
    for page, items in enumerate(
        (_full_page(1), _full_page(2), [qiita_item("last")]), 1
    ):
        media.answer(
            qiita_items_url(),
            slow_reply(items, silent=29.9),
            page=str(page),
            per_page="100",
        )

    fetched, _ = _fetch_timed(media, zenn="")

    assert len(fetched.articles) == 201
    assert fetched.failed_sources == ()


def test_the_wait_for_the_interval_does_not_count_against_the_30_seconds() -> None:
    """Half a second of waiting plus 29.8 seconds of answer is within the limit."""
    media = FakeMedia()
    serve_qiita(media, _full_page(1), [qiita_item("last")])
    media.answer(
        qiita_items_url(),
        slow_reply(_full_page(1), silent=0.5),
        page="1",
        per_page="100",
    )
    media.answer(
        qiita_items_url(),
        slow_reply([qiita_item("last")], silent=29.8),
        page="2",
        per_page="100",
    )

    fetched, _ = _fetch_timed(media, zenn="")

    assert len(fetched.articles) == 101
    assert fetched.failed_sources == ()
