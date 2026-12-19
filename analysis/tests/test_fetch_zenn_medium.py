"""Fetch the owner's articles from Zenn (docs/design.md 4.1)."""

from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest

from tech_blog_wordcloud.articles import Article
from tech_blog_wordcloud.media_http import PacedClient
from tech_blog_wordcloud.media_json import MediaFailedError
from tech_blog_wordcloud.zenn import fetch_zenn
from tests.fake_media import (
    USER_AGENT,
    ZENN_HOST,
    ZENN_USER,
    FakeMedia,
    Reply,
    bytes_reply,
    connection_refused,
    fetch,
    json_reply,
    redirect_reply,
    serve_zenn,
    zenn_body,
    zenn_entry,
    zenn_list_url,
)
from tests.fast_forward_clock import run_fast_forward

JST = timezone(timedelta(hours=9))


def _fetch_zenn(
    media: FakeMedia, username: str = ZENN_USER
) -> tuple[tuple[Article, ...], tuple[str, ...]]:
    fetched = fetch(media, zenn_username=username)
    return fetched.articles, fetched.failed_sources


def _slugs(articles: tuple[Article, ...]) -> list[str]:
    return [article.source_id for article in articles]


def _list_query(page: int, username: str = ZENN_USER) -> dict[str, str]:
    return {"username": username, "order": "latest", "page": str(page)}


def _answer_list(media: FakeMedia, reply: Reply, page: int = 1) -> None:
    media.answer(zenn_list_url(), reply, **_list_query(page))


def _list_payload(slugs: list[str], next_page: object) -> dict[str, object]:
    return {
        "articles": [zenn_entry(slug) for slug in slugs],
        "next_page": next_page,
    }


# --- the articles


def test_an_article_is_returned_with_its_list_entry_and_its_own_body() -> None:
    """The fields come from the entry and the html from the body of the article."""
    media = FakeMedia()
    media.serve(
        zenn_list_url(),
        {
            "articles": [
                zenn_entry(
                    "tomato-01",
                    title="トマトの育て方",
                    path="/garden-notes/articles/tomato-01",
                    published_at="2026-03-01T21:15:30.250+09:00",
                    body_updated_at="2031-01-01T00:00:00.000+09:00",
                )
            ],
            "next_page": None,
        },
        **_list_query(1),
    )
    media.serve(
        f"{zenn_list_url()}/tomato-01",
        zenn_body("<p>赤くなるまで待つ。</p>", title="別の題"),
    )

    articles, failed = _fetch_zenn(media)

    assert failed == ()
    assert articles == (
        Article(
            source="zenn",
            source_id="tomato-01",
            title="トマトの育て方",
            url="https://zenn.dev/garden-notes/articles/tomato-01",
            published_at=datetime(2026, 3, 1, 21, 15, 30, 250000, tzinfo=JST),
            html="<p>赤くなるまで待つ。</p>",
        ),
    )


def test_the_list_and_each_body_are_asked_with_the_addresses_of_the_design() -> None:
    """The list is asked from page 1 and the body of each article by its slug."""
    media = FakeMedia()
    serve_zenn(media, [zenn_entry("a"), zenn_entry("b")])

    _fetch_zenn(media)

    # The order of the parameters is not part of the contract.
    assert sorted(
        (seen.method, seen.url, tuple(sorted(seen.query.items())))
        for seen in media.seen
    ) == sorted(
        [
            (
                "GET",
                f"https://{ZENN_HOST}/api/articles",
                tuple(sorted(_list_query(1).items())),
            ),
            ("GET", f"https://{ZENN_HOST}/api/articles/a", ()),
            ("GET", f"https://{ZENN_HOST}/api/articles/b", ()),
        ]
    )


def test_every_page_is_followed_until_there_is_no_next_page() -> None:
    """Each article of each page arrives with its body, in the order of the list."""
    media = FakeMedia()
    serve_zenn(
        media,
        [zenn_entry("a1"), zenn_entry("a2")],
        [zenn_entry("b1")],
        [zenn_entry("c1"), zenn_entry("c2")],
    )

    articles, failed = _fetch_zenn(media)

    assert _slugs(articles) == ["a1", "a2", "b1", "c1", "c2"]
    assert [article.html for article in articles] == [
        f"<p>{slug} の苗</p>" for slug in ("a1", "a2", "b1", "c1", "c2")
    ]
    assert failed == ()
    pages = [seen.query["page"] for seen in media.seen if "page" in seen.query]
    assert pages == ["1", "2", "3"]


def test_the_next_page_is_the_one_the_list_names() -> None:
    """A list that skips a page is followed to where it points."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload(["a"], 3), **_list_query(1))
    media.serve(zenn_list_url(), _list_payload(["b"], None), **_list_query(3))
    for slug in ("a", "b"):
        media.serve(f"{zenn_list_url()}/{slug}", zenn_body("<p>本文</p>"))

    articles, failed = _fetch_zenn(media)

    assert (_slugs(articles), failed) == (["a", "b"], ())


def test_an_account_without_articles_gives_nothing_and_no_failure() -> None:
    """An empty list that ends is a result, not a failure."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload([], None), **_list_query(1))

    assert _fetch_zenn(media) == ((), ())
    assert len(media.seen) == 1


def test_an_article_listed_again_on_a_later_page_is_fetched_and_returned_once() -> None:
    """New articles push old ones onto the next page; the first entry is kept."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload(["a", "b"], 2), **_list_query(1))
    media.serve(
        zenn_list_url(),
        {
            "articles": [zenn_entry("b", title="後から出た同じ記事"), zenn_entry("c")],
            "next_page": None,
        },
        **_list_query(2),
    )
    for slug in ("a", "b", "c"):
        media.serve(f"{zenn_list_url()}/{slug}", zenn_body(f"<p>{slug}</p>"))

    articles, failed = _fetch_zenn(media)

    assert _slugs(articles) == ["a", "b", "c"]
    assert articles[1].title == zenn_entry("b")["title"]
    assert [seen.url for seen in media.seen].count(f"{zenn_list_url()}/b") == 1
    assert failed == ()


# --- the account name and the slug


@pytest.mark.parametrize(
    "username",
    ["a b", "a&b=c", "a#b", "a+b", "a%b", "a/b", "日本語", "a?b"],
)
def test_the_username_is_one_value_of_the_query(username: str) -> None:
    """Whatever the name holds, it cannot add a parameter or end the query."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload([], None), **_list_query(1, username))

    assert _fetch_zenn(media, username) == ((), ())
    assert [seen.query["username"] for seen in media.seen] == [username]
    assert media.unexpected == []


@pytest.mark.parametrize(
    ("slug", "escaped"),
    [
        pytest.param("a b", "a%20b", id="space"),
        pytest.param("a/b", "a%2Fb", id="slash"),
        pytest.param("a?b#c", "a%3Fb%23c", id="query-and-fragment"),
        pytest.param("a%b", "a%25b", id="percent"),
        pytest.param("日本", "%E6%97%A5%E6%9C%AC", id="non-ascii"),
        pytest.param("a-b_c.d~e", "a-b_c.d~e", id="unreserved"),
        pytest.param("..", "%2E%2E", id="dots"),
    ],
)
def test_the_slug_is_one_escaped_segment_of_the_path(slug: str, escaped: str) -> None:
    """Whatever the slug holds, it cannot reach another path or the query."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload([slug], None), **_list_query(1))
    media.serve(f"{zenn_list_url()}/{escaped}", zenn_body("<p>本文</p>"))

    articles, failed = _fetch_zenn(media)

    assert media.unexpected == []
    assert (_slugs(articles), failed) == ([slug], ())


# --- the dates


@pytest.mark.parametrize(
    ("published_at", "moment"),
    [
        pytest.param(
            "2026-03-01T21:15:30.250+09:00",
            datetime(2026, 3, 1, 12, 15, 30, 250000, tzinfo=UTC),
            id="+9",
        ),
        pytest.param(
            "2026-03-01T21:15:30Z", datetime(2026, 3, 1, 21, 15, 30, tzinfo=UTC), id="z"
        ),
        pytest.param(
            "2026-03-01T21:15:30-03:30",
            datetime(2026, 3, 2, 0, 45, 30, tzinfo=UTC),
            id="-3:30",
        ),
    ],
)
def test_a_date_with_a_time_zone_is_read_as_the_moment_it_names(
    published_at: str, moment: datetime
) -> None:
    """The time zone is part of the answer, whichever way it is written."""
    media = FakeMedia()
    serve_zenn(media, [zenn_entry("a", published_at=published_at)])

    [article] = fetch(media, zenn_username=ZENN_USER).articles

    assert article.published_at == moment
    assert article.published_at.tzinfo is not None


# --- what counts as a failure


_WRONG_KINDS: dict[str, object] = {
    "null": None,
    "number": 1,
    "true": True,
    "text": "a",
    "array": ["a"],
    "empty-array": [],
    "object": {"a": "b"},
}
_ENTRY_FIELDS = ("slug", "title", "path", "published_at")


# What an endpoint can answer wrongly, whatever it should have answered. With the
# answer that the endpoint would give if the status were 200, so that only the
# status can make the reply unusable.
def _unreadable(valid: object) -> list[pytest.ParameterSet]:
    return [
        pytest.param(connection_refused(), id="no-connection"),
        *[
            pytest.param(json_reply(valid, status), id=f"status-{status}")
            for status in (201, 204, 301, 302, 304, 400, 403, 404, 429, 500, 503)
        ],
        pytest.param(bytes_reply(b""), id="empty-body"),
        pytest.param(bytes_reply(b"not json"), id="text"),
        pytest.param(bytes_reply(b'{"articles": ['), id="truncated-json"),
        pytest.param(bytes_reply(b"\xff\xfe\xfa\xfb"), id="not-utf8"),
        pytest.param(bytes_reply(b"<html></html>"), id="html"),
    ]


_UNREADABLE = _unreadable({"articles": [], "next_page": None})
_UNREADABLE_BODY = _unreadable(zenn_body("<p>本文</p>"))

_BAD_LISTS = [
    pytest.param(json_reply(payload), id=f"list-{name}")
    for name, payload in _WRONG_KINDS.items()
    if name != "object"
] + [
    pytest.param(json_reply({"next_page": None}), id="articles-missing"),
    *[
        pytest.param(
            json_reply({"articles": payload, "next_page": None}), id=f"articles-{name}"
        )
        for name, payload in _WRONG_KINDS.items()
        if name not in {"array", "empty-array"}
    ],
    *[
        pytest.param(
            json_reply({"articles": [payload], "next_page": None}), id=f"entry-{name}"
        )
        for name, payload in _WRONG_KINDS.items()
        if name != "object"
    ],
    *[
        pytest.param(
            json_reply(
                {
                    "articles": [
                        {k: v for k, v in zenn_entry("a").items() if k != field}
                    ],
                    "next_page": None,
                }
            ),
            id=f"{field}-missing",
        )
        for field in _ENTRY_FIELDS
    ],
    *[
        pytest.param(
            json_reply(
                {"articles": [zenn_entry("a", **{field: value})], "next_page": None}
            ),
            id=f"{field}-{name}",
        )
        for field in _ENTRY_FIELDS
        for name, value in _WRONG_KINDS.items()
        if name != "text"
    ],
    *[
        pytest.param(
            json_reply(
                {
                    "articles": [zenn_entry("a", published_at=value)],
                    "next_page": None,
                }
            ),
            id=f"date-{name}",
        )
        for name, value in {
            "empty": "",
            "words": "yesterday",
            "no-time-zone": "2026-03-01T21:15:30",
            "date-only": "2026-03-01",
            "no-time-zone-with-fraction": "2026-03-01T21:15:30.250",
        }.items()
    ],
]

_BAD_NEXT_PAGES: dict[str, object] = {
    "missing": ...,
    "text": "2",
    "fraction": 2.0,
    "true": True,
    "array": [2],
    "object": {"page": 2},
    "same-page": 1,
    "zero": 0,
    "negative": -1,
}


def _next_page_payload(value: object) -> dict[str, object]:
    payload: dict[str, object] = {"articles": [zenn_entry("a")]}
    if value is not ...:
        payload["next_page"] = value
    return payload


_BAD_NEXT_PAGE_REPLIES = [
    pytest.param(json_reply(_next_page_payload(value)), id=f"next-page-{name}")
    for name, value in _BAD_NEXT_PAGES.items()
]
_BAD_BODIES = [
    pytest.param(json_reply(payload), id=f"body-{name}")
    for name, payload in _WRONG_KINDS.items()
    if name != "object"
] + [
    pytest.param(json_reply({}), id="article-missing"),
    *[
        pytest.param(json_reply({"article": payload}), id=f"article-{name}")
        for name, payload in _WRONG_KINDS.items()
        if name != "object"
    ],
    pytest.param(json_reply({"article": {}}), id="body-html-missing"),
    *[
        pytest.param(
            json_reply({"article": {"body_html": payload}}), id=f"body-html-{name}"
        )
        for name, payload in _WRONG_KINDS.items()
        if name != "text"
    ],
]


@pytest.mark.parametrize("reply", [*_UNREADABLE, *_BAD_LISTS, *_BAD_NEXT_PAGE_REPLIES])
@pytest.mark.parametrize("page", [1, 2])
def test_a_list_that_cannot_be_used_fails_zenn_and_loses_the_pages_before_it(
    reply: Reply, page: int
) -> None:
    """Whatever is wrong with any page of the list, Zenn is named and gives nothing."""
    media = FakeMedia()
    serve_zenn(media, [zenn_entry("a")], [zenn_entry("b")], [zenn_entry("c")])
    _answer_list(media, reply, page)

    articles, failed = _fetch_zenn(media)

    assert failed == ("zenn",)
    assert articles == ()


@pytest.mark.parametrize("reply", [*_UNREADABLE_BODY, *_BAD_BODIES])
@pytest.mark.parametrize("slug", ["a", "b"])
def test_a_body_that_cannot_be_used_fails_zenn_and_loses_the_other_articles(
    reply: Reply, slug: str
) -> None:
    """One body is enough to fail the whole medium, wherever it comes."""
    media = FakeMedia()
    serve_zenn(media, [zenn_entry("a")], [zenn_entry("b")])
    media.answer(f"{zenn_list_url()}/{slug}", reply)

    articles, failed = _fetch_zenn(media)

    assert failed == ("zenn",)
    assert articles == ()


@pytest.mark.parametrize("next_page", [2, 3, 10])
def test_a_page_without_articles_cannot_be_followed_by_another(next_page: int) -> None:
    """A list that always points on while empty would never end."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload([], next_page), **_list_query(1))

    articles, failed = _fetch_zenn(media)

    assert (articles, failed) == ((), ("zenn",))
    assert len(media.seen) == 1


@pytest.mark.parametrize("status", [301, 302, 307, 308])
def test_a_redirect_is_not_followed_and_fails_zenn(status: int) -> None:
    """The new address would answer well, and still the redirect is a failure."""
    media = FakeMedia()
    moved = f"https://{ZENN_HOST}/api/moved"
    _answer_list(media, redirect_reply(moved, status))
    media.serve(moved, _list_payload([], None))

    articles, failed = _fetch_zenn(media)

    assert (articles, failed) == ((), ("zenn",))
    assert [seen.url for seen in media.seen] == [zenn_list_url()]


def test_a_list_that_points_back_to_an_earlier_page_fails_instead_of_looping() -> None:
    """The next page must be after the current one, or the list would never end."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload(["a"], 2), **_list_query(1))
    media.serve(zenn_list_url(), _list_payload(["b"], 1), **_list_query(2))

    articles, failed = _fetch_zenn(media)

    assert (articles, failed) == ((), ("zenn",))
    assert [seen.query.get("page") for seen in media.seen] == ["1", "2"]


def test_the_project_is_named_in_the_user_agent() -> None:
    """Zenn can see who is asking."""
    media = FakeMedia()
    serve_zenn(media, [zenn_entry("a")], [zenn_entry("b")])

    _fetch_zenn(media)

    assert len(media.seen) == 4
    assert {seen.user_agent for seen in media.seen} == {USER_AGENT}


def test_a_list_that_does_not_end_fails_and_says_so() -> None:
    """The reason is the list, not the transport or the shape of one entry."""
    media = FakeMedia()
    media.serve(zenn_list_url(), _list_payload(["a"], 1), **_list_query(1))

    async def run() -> list[Article]:
        async with httpx.AsyncClient(
            transport=media, timeout=httpx.Timeout(None)
        ) as client:
            return await fetch_zenn(PacedClient(client), ZENN_USER)

    with pytest.raises(MediaFailedError, match=r"^the list does not come to an end$"):
        run_fast_forward(run())
