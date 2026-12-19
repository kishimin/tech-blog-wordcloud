"""Fetch the owner's articles from Qiita (docs/design.md 4.1)."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from tech_blog_wordcloud.articles import Article
from tests.fake_media import (
    QIITA_HOST,
    QIITA_PAGE_SIZE,
    QIITA_USER,
    USER_AGENT,
    FakeMedia,
    Reply,
    bytes_reply,
    connection_refused,
    fetch,
    json_reply,
    qiita_item,
    qiita_items_url,
    redirect_reply,
    serve_qiita,
)

JST = timezone(timedelta(hours=9))


def _fetch_qiita(media: FakeMedia) -> tuple[tuple[Article, ...], tuple[str, ...]]:
    fetched = fetch(media, qiita_user_id=QIITA_USER)
    return fetched.articles, fetched.failed_sources


def _page_ids(page: int, size: int = QIITA_PAGE_SIZE) -> list[str]:
    return [f"p{page}-{number:03d}" for number in range(size)]


def _page(page: int, size: int = QIITA_PAGE_SIZE) -> list[dict[str, object]]:
    return [qiita_item(item_id) for item_id in _page_ids(page, size)]


def _ids(articles: tuple[Article, ...]) -> list[str]:
    return [article.source_id for article in articles]


# --- the articles


def test_an_article_is_returned_with_what_the_list_says_about_it() -> None:
    """Each field of the article comes from the field the design names."""
    media = FakeMedia()
    serve_qiita(
        media,
        [
            qiita_item(
                "abc123",
                title="豆の煮方",
                url="https://qiita.com/kitchen-notes/items/abc123",
                created_at="2026-01-05T08:30:00+09:00",
                rendered_body="<p>弱火で煮る。</p>",
                updated_at="2030-01-01T00:00:00+09:00",
            )
        ],
    )

    articles, failed = _fetch_qiita(media)

    assert failed == ()
    assert articles == (
        Article(
            source="qiita",
            source_id="abc123",
            title="豆の煮方",
            url="https://qiita.com/kitchen-notes/items/abc123",
            published_at=datetime(2026, 1, 5, 8, 30, tzinfo=JST),
            html="<p>弱火で煮る。</p>",
        ),
    )


def test_the_articles_keep_the_order_of_the_list() -> None:
    """Pages follow each other, and each page keeps its own order."""
    media = FakeMedia()
    serve_qiita(media, _page(1), _page(2, 3))

    articles, _ = _fetch_qiita(media)

    assert _ids(articles) == [
        item["id"] for page in (_page(1), _page(2, 3)) for item in page
    ]


def test_an_account_without_articles_gives_nothing_and_no_failure() -> None:
    """An empty list is a result, not a failure."""
    media = FakeMedia()
    serve_qiita(media, [])

    assert _fetch_qiita(media) == ((), ())


# --- the pages


def test_the_list_is_asked_from_page_one_with_a_hundred_items_per_page() -> None:
    """The first request names the page and the size, and nothing else is sent."""
    media = FakeMedia()
    serve_qiita(media, _page(1, 3))

    _fetch_qiita(media)

    [seen] = media.seen
    assert (seen.method, seen.url) == (
        "GET",
        f"https://{QIITA_HOST}/api/v2/users/{QIITA_USER}/items",
    )
    assert seen.query == {"page": "1", "per_page": "100"}


def test_every_page_is_followed_until_one_holds_fewer_than_a_hundred_items() -> None:
    """Two full pages and a short one are all read, and no page after the short one."""
    media = FakeMedia()
    serve_qiita(media, _page(1), _page(2), _page(3, 37))

    articles, failed = _fetch_qiita(media)

    assert [seen.query["page"] for seen in media.seen] == ["1", "2", "3"]
    assert len(articles) == 237
    assert failed == ()


@pytest.mark.parametrize("size", [0, 1, 99])
def test_a_page_with_fewer_than_a_hundred_items_is_the_last(size: int) -> None:
    """Not even an empty page is asked for after a page that is not full."""
    media = FakeMedia()
    serve_qiita(media, _page(1, size))

    articles, failed = _fetch_qiita(media)

    assert len(media.seen) == 1
    assert len(articles) == size
    assert failed == ()


def test_a_full_page_is_followed_by_one_more_that_may_be_empty() -> None:
    """Exactly a hundred items cannot tell that nothing follows."""
    media = FakeMedia()
    serve_qiita(media, _page(1), [])

    articles, failed = _fetch_qiita(media)

    assert [seen.query["page"] for seen in media.seen] == ["1", "2"]
    assert len(articles) == 100
    assert failed == ()


def test_private_articles_are_left_out_but_still_count_towards_a_full_page() -> None:
    """Counting after the private ones are dropped would stop at the first page."""
    media = FakeMedia()
    first = [
        qiita_item(f"p1-{number:03d}", private=number % 2 == 0)
        for number in range(QIITA_PAGE_SIZE)
    ]
    serve_qiita(media, first, _page(2, 2))

    articles, failed = _fetch_qiita(media)

    assert _ids(articles) == [f"p1-{number:03d}" for number in range(1, 100, 2)] + [
        "p2-000",
        "p2-001",
    ]
    assert failed == ()


def test_an_article_listed_again_on_a_later_page_is_returned_once() -> None:
    """New articles push old ones onto the next page; the first form is kept."""
    media = FakeMedia()
    last = _page_ids(1)[-1]
    again = qiita_item(last, title="後から出た同じ記事")
    serve_qiita(media, _page(1), [again, qiita_item("fresh")])

    articles, failed = _fetch_qiita(media)

    assert _ids(articles) == [*_page_ids(1), "fresh"]
    assert articles[99].title == qiita_item(last)["title"]
    assert failed == ()


# --- the account name


@pytest.mark.parametrize(
    ("user_id", "escaped"),
    [
        pytest.param("a b", "a%20b", id="space"),
        pytest.param("a/b", "a%2Fb", id="slash"),
        pytest.param("a?b#c", "a%3Fb%23c", id="query-and-fragment"),
        pytest.param("a&b=c+d", "a%26b%3Dc%2Bd", id="query-characters"),
        pytest.param("a%b", "a%25b", id="percent"),
        pytest.param("台所", "%E5%8F%B0%E6%89%80", id="non-ascii"),
        pytest.param("a-b_c.d~e", "a-b_c.d~e", id="unreserved"),
        pytest.param(".", "%2E", id="dot"),
        pytest.param("..", "%2E%2E", id="dots"),
    ],
)
def test_the_user_id_is_one_escaped_segment_of_the_path(
    user_id: str, escaped: str
) -> None:
    """Whatever the id holds, it cannot reach another path or the query."""
    media = FakeMedia()
    media.serve(
        qiita_items_url(escaped),
        [qiita_item("only")],
        page="1",
        per_page="100",
    )

    fetched = fetch(media, qiita_user_id=user_id)

    assert media.unexpected == []
    assert _ids(fetched.articles) == ["only"]


# --- the dates


@pytest.mark.parametrize(
    ("created_at", "published_at"),
    [
        pytest.param(
            "2026-01-05T08:30:00+09:00",
            datetime(2026, 1, 4, 23, 30, tzinfo=UTC),
            id="+9",
        ),
        pytest.param(
            "2026-01-05T08:30:00-03:30",
            datetime(2026, 1, 5, 12, 0, tzinfo=UTC),
            id="-3:30",
        ),
        pytest.param(
            "2026-01-05T08:30:00Z", datetime(2026, 1, 5, 8, 30, tzinfo=UTC), id="z"
        ),
        pytest.param(
            "2026-01-05T08:30:00.250+00:00",
            datetime(2026, 1, 5, 8, 30, 0, 250000, tzinfo=UTC),
            id="fraction",
        ),
    ],
)
def test_a_date_with_a_time_zone_is_read_as_the_moment_it_names(
    created_at: str, published_at: datetime
) -> None:
    """The time zone is part of the answer, whichever way it is written."""
    media = FakeMedia()
    serve_qiita(media, [qiita_item("a", created_at=created_at)])

    [article] = fetch(media, qiita_user_id=QIITA_USER).articles

    assert article.published_at == published_at
    assert article.published_at.tzinfo is not None


# --- what counts as a failure

_BAD_BODIES = [
    pytest.param(bytes_reply(b""), id="empty-body"),
    pytest.param(bytes_reply(b"not json"), id="text"),
    pytest.param(bytes_reply(b'[{"id": "a"'), id="truncated-json"),
    pytest.param(bytes_reply(b"\xff\xfe\xfa\xfb"), id="not-utf8"),
    pytest.param(bytes_reply(b"<html></html>"), id="html"),
]
_BAD_STATUSES = [
    pytest.param(json_reply([qiita_item("a")], status), id=f"status-{status}")
    for status in (201, 204, 301, 302, 304, 400, 403, 404, 429, 500, 503)
]
_WRONG_KINDS: dict[str, object] = {
    "null": None,
    "number": 1,
    "true": True,
    "text": "a",
    "array": ["a"],
    "object": {"a": "b"},
}
_NOT_AN_ARRAY = [
    pytest.param(json_reply(payload), id=name) for name, payload in _WRONG_KINDS.items()
]
_NOT_AN_OBJECT = [
    pytest.param(json_reply([payload]), id=f"item-{name}")
    for name, payload in _WRONG_KINDS.items()
    if name != "object"
]
_NOT_A_BOOLEAN: dict[str, object] = {
    "null": None,
    "false-text": "false",
    "true-text": "true",
    "zero": 0,
    "one": 1,
    "array": [],
}
_STRING_FIELDS = ("id", "title", "url", "created_at", "rendered_body")
_BAD_FIELDS = (
    [
        pytest.param(
            json_reply([{k: v for k, v in qiita_item("a").items() if k != field}]),
            id=f"{field}-missing",
        )
        for field in (*_STRING_FIELDS, "private")
    ]
    + [
        pytest.param(
            json_reply([qiita_item("a", **{field: value})]), id=f"{field}-{name}"
        )
        for field in _STRING_FIELDS
        for name, value in _WRONG_KINDS.items()
        if name != "text"
    ]
    + [
        pytest.param(json_reply([qiita_item("a", private=value)]), id=f"private-{name}")
        for name, value in _NOT_A_BOOLEAN.items()
    ]
)
_BAD_DATES = [
    pytest.param(json_reply([qiita_item("a", created_at=value)]), id=f"date-{name}")
    for name, value in {
        "empty": "",
        "words": "yesterday",
        "no-time-zone": "2026-01-05T08:30:00",
        "date-only": "2026-01-05",
        "no-time-zone-with-fraction": "2026-01-05T08:30:00.250",
    }.items()
]
_FAILURES = [
    pytest.param(connection_refused(), id="no-connection"),
    *_BAD_STATUSES,
    *_BAD_BODIES,
    *_NOT_AN_ARRAY,
    *_NOT_AN_OBJECT,
    *_BAD_FIELDS,
    *_BAD_DATES,
]


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_is_not_followed_and_fails_qiita(status: int) -> None:
    """The new address would answer well, and still the redirect is a failure."""
    media = FakeMedia()
    moved = qiita_items_url("moved")
    media.answer(
        qiita_items_url(),
        redirect_reply(f"{moved}?page=1&per_page=100", status),
        page="1",
        per_page="100",
    )
    media.serve(moved, [qiita_item("a")], page="1", per_page="100")

    articles, failed = _fetch_qiita(media)

    assert (articles, failed) == ((), ("qiita",))
    assert [seen.url for seen in media.seen] == [qiita_items_url()]


@pytest.mark.parametrize("reply", _FAILURES)
def test_a_failing_qiita_is_reported_and_returns_no_article(reply: Reply) -> None:
    """Whatever goes wrong with the list, Qiita is named and gives nothing."""
    media = FakeMedia()
    media.answer(qiita_items_url(), reply, page="1", per_page="100")

    articles, failed = _fetch_qiita(media)

    assert failed == ("qiita",)
    assert articles == ()


@pytest.mark.parametrize("reply", _FAILURES)
def test_a_failure_on_a_later_page_loses_the_pages_before_it(reply: Reply) -> None:
    """A half list would make the counts look complete, so none of it is kept."""
    media = FakeMedia()
    serve_qiita(media, _page(1))
    media.answer(qiita_items_url(), reply, page="2", per_page="100")

    articles, failed = _fetch_qiita(media)

    assert failed == ("qiita",)
    assert articles == ()


def test_a_private_article_with_an_unexpected_shape_still_fails_qiita() -> None:
    """Every item has the shape the design describes, whether it is private or not."""
    media = FakeMedia()
    serve_qiita(media, [qiita_item("a"), qiita_item("b", private=True, title=None)])

    articles, failed = _fetch_qiita(media)

    assert (articles, failed) == ((), ("qiita",))


def test_the_project_is_named_in_the_user_agent() -> None:
    """Qiita can see who is asking."""
    media = FakeMedia()
    serve_qiita(media, _page(1), _page(2, 1))

    _fetch_qiita(media)

    assert {seen.user_agent for seen in media.seen} == {USER_AGENT}
