"""Stand-ins for Qiita and Zenn that answer an httpx client without a network."""

# The two media are reproduced as docs/design.md 4.1 describes their public
# endpoints. A request the design does not name is never answered: it raises, and it
# is also remembered, because the program under test may turn the exception into
# "this medium failed".
#
# The stub honours the read timeout httpx passes to its transport, as the real
# transport does. Otherwise httpx's default of 5 seconds would go unnoticed here and
# cut off a slow but acceptable response in production.
#
# All articles are invented.

# pyright: strict

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import httpx

QIITA = "qiita"
ZENN = "zenn"
QIITA_USER_ID = "kitchen-notes"
ZENN_USERNAME = "garden-notes"

QIITA_PAGE_SIZE = 100
# Two full pages and a short one.
QIITA_ITEMS = 230
# Every seventh item is private, so each page holds fewer than 100 public ones: a
# reader that counts after dropping the private items would stop too early.
QIITA_PRIVATE_EVERY = 7
ZENN_PAGE_SIZES = (3, 2, 2)

QIITA_FIRST_PAGE = "qiita-page-1"
QIITA_LATER_PAGE = "qiita-page-2"
ZENN_FIRST_PAGE = "zenn-page-1"
ZENN_LATER_PAGE = "zenn-page-2"
ZENN_ONE_ARTICLE = "zenn-article-garden-04"

REDIRECT = 302
JST = timezone(timedelta(hours=9))
FIRST_PUBLISHED = datetime(2026, 1, 5, 8, 30, tzinfo=JST)

type Reply = Callable[[httpx.Request, bytes], Awaitable[httpx.Response]]


@dataclass(frozen=True)
class PublishedArticle:
    """What a reader of the medium can see of one article."""

    source: str
    source_id: str
    title: str
    url: str
    published_at: datetime
    html: str


@dataclass(frozen=True)
class Call:
    """One request the program sent, with the loop's time when it started."""

    source: str
    started_at: float
    user_agent: str


# --- ways to answer


async def _wait_for_bytes(request: httpx.Request, seconds: float) -> None:
    limit: float | None = request.extensions.get("timeout", {}).get("read")
    if limit is not None and seconds > limit:
        await asyncio.sleep(limit)
        message = f"no bytes within the client's read timeout of {limit} s"
        raise httpx.ReadTimeout(message, request=request)
    await asyncio.sleep(seconds)


class _Trickle(httpx.AsyncByteStream):
    """Sends the body in one piece per second."""

    def __init__(self, request: httpx.Request, body: bytes, seconds: int) -> None:
        self._request = request
        self._body = body
        self._seconds = seconds

    async def __aiter__(self) -> AsyncIterator[bytes]:
        size = -(-len(self._body) // self._seconds)
        for second in range(self._seconds):
            await _wait_for_bytes(self._request, 1)
            yield self._body[second * size : (second + 1) * size]


def _json_response(body: bytes, status: int = 200) -> httpx.Response:
    return httpx.Response(
        status, headers={"content-type": "application/json"}, content=body
    )


async def answer(_request: httpx.Request, body: bytes) -> httpx.Response:
    """Answer normally and at once."""
    return _json_response(body)


async def refuse_connection(request: httpx.Request, _body: bytes) -> httpx.Response:
    """Fail the way httpx does when no connection can be made."""
    message = "connection refused"
    raise httpx.ConnectError(message, request=request)


async def answer_unexpected_shape(
    _request: httpx.Request, _body: bytes
) -> httpx.Response:
    """Send valid JSON that has nothing of what any of the endpoints returns."""
    return _json_response(b'{"unexpected": "shape"}')


def answer_with_status(status: int) -> Reply:
    """Send another status with the normal body, so only the status is wrong."""

    async def reply(request: httpx.Request, body: bytes) -> httpx.Response:
        response = _json_response(body, status)
        if status == REDIRECT:
            # Following it would be an unexpected request.
            response.headers["location"] = str(request.url.copy_with(path="/moved"))
        return response

    return reply


def answer_after(seconds: float) -> Reply:
    """Send nothing for the given time, then the whole normal response."""

    async def reply(request: httpx.Request, body: bytes) -> httpx.Response:
        await _wait_for_bytes(request, seconds)
        return _json_response(body)

    return reply


def answer_in_pieces(*, silent: int, trickling: int) -> Reply:
    """Stay silent, send the headers, then trickle the normal body."""

    async def reply(request: httpx.Request, body: bytes) -> httpx.Response:
        await _wait_for_bytes(request, silent)
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            stream=_Trickle(request, body, trickling),
        )

    return reply


# --- the published articles


def _qiita_item(number: int) -> tuple[PublishedArticle, dict[str, object]]:
    item_id = f"{number:020x}"
    published_at = FIRST_PUBLISHED + timedelta(hours=number)
    article = PublishedArticle(
        source=QIITA,
        source_id=item_id,
        title=f"台所の記録 {number}",
        url=f"https://qiita.com/{QIITA_USER_ID}/items/{item_id}",
        published_at=published_at,
        html=f"<p>{number} 回目の煮込みを振り返る。</p>\n",
    )
    return article, {
        "id": item_id,
        "title": article.title,
        "url": article.url,
        "created_at": published_at.isoformat(),
        # Differs from created_at, which is the date the design asks for.
        "updated_at": (published_at + timedelta(days=400)).isoformat(),
        "rendered_body": article.html,
        "body": f"{number} 回目の煮込みを振り返る。\n",
        "private": number % QIITA_PRIVATE_EVERY == 0,
        "likes_count": number,
        "tags": [{"name": "cooking", "versions": []}],
        "user": {"id": QIITA_USER_ID},
    }


def _zenn_article(number: int) -> tuple[PublishedArticle, dict[str, object]]:
    slug = f"garden-{number:02d}"
    path = f"/{ZENN_USERNAME}/articles/{slug}"
    # Another offset than Qiita's, and fractions of a second.
    published_at = datetime(2026, 3, number, 21, 15, 30, 250000, tzinfo=UTC)
    article = PublishedArticle(
        source=ZENN,
        source_id=slug,
        title=f"庭の記録 {number}",
        url=f"https://zenn.dev{path}",
        published_at=published_at,
        html=f'<p data-line="0" class="code-line">{number} 本目の苗を植えた。</p>\n',
    )
    return article, {
        "id": 70000 + number,
        "post_type": "Article",
        "slug": slug,
        "title": article.title,
        "path": path,
        "published_at": published_at.isoformat(timespec="milliseconds"),
        "body_updated_at": (published_at + timedelta(days=400)).isoformat(),
        "liked_count": number,
        "user": {"username": ZENN_USERNAME},
    }


type _Address = tuple[str, tuple[tuple[str, str], ...]]


def _address(url: str, **query: str) -> _Address:
    return url, tuple(sorted(query.items()))


class MediaStub(httpx.AsyncBaseTransport):
    """Both media behind one transport; `replies` changes how endpoints answer."""

    def __init__(self, replies: Mapping[str, Reply] | None = None) -> None:
        """Publish the articles and set the replies that differ from normal."""
        self.calls: list[Call] = []
        self.unexpected: list[str] = []
        self.public: dict[str, list[PublishedArticle]] = {QIITA: [], ZENN: []}
        self._endpoints: dict[_Address, tuple[str, bytes]] = {}
        self._replies = dict(replies or {})
        self._publish_qiita()
        self._publish_zenn()
        names = {name for name, _ in self._endpoints.values()}
        assert set(self._replies) <= names, "a reply is set for an unknown endpoint"

    def _serve(self, name: str, address: _Address, payload: object) -> None:
        self._endpoints[address] = (name, json.dumps(payload).encode())

    def _publish_qiita(self) -> None:
        items: list[dict[str, object]] = []
        for number in range(1, QIITA_ITEMS + 1):
            article, item = _qiita_item(number)
            items.append(item)
            if item["private"] is False:
                self.public[QIITA].append(article)
        url = f"https://qiita.com/api/v2/users/{QIITA_USER_ID}/items"
        # The page after the last one exists and is empty, as on Qiita.
        for page in range(1, QIITA_ITEMS // QIITA_PAGE_SIZE + 3):
            start = (page - 1) * QIITA_PAGE_SIZE
            self._serve(
                f"qiita-page-{page}",
                _address(url, page=str(page), per_page=str(QIITA_PAGE_SIZE)),
                items[start : start + QIITA_PAGE_SIZE],
            )

    def _publish_zenn(self) -> None:
        url = "https://zenn.dev/api/articles"
        number = 0
        for page, size in enumerate(ZENN_PAGE_SIZES, start=1):
            entries: list[dict[str, object]] = []
            for _ in range(size):
                number += 1
                article, entry = _zenn_article(number)
                self.public[ZENN].append(article)
                entries.append(entry)
                self._serve(
                    f"zenn-article-{article.source_id}",
                    _address(f"{url}/{article.source_id}"),
                    {"article": {**entry, "body_html": article.html}},
                )
            self._serve(
                f"zenn-page-{page}",
                _address(url, username=ZENN_USERNAME, order="latest", page=str(page)),
                {
                    "articles": entries,
                    "next_page": page + 1 if page < len(ZENN_PAGE_SIZES) else None,
                },
            )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Answer a request of the design, and fail any other."""
        url = str(request.url.copy_with(query=None))
        query = tuple(sorted(request.url.params.multi_items()))
        endpoint = self._endpoints.get((url, query))
        if request.method != "GET" or endpoint is None:
            self.unexpected.append(f"{request.method} {request.url}")
            message = f"unexpected request: {self.unexpected[-1]}"
            raise AssertionError(message)
        name, body = endpoint
        self.calls.append(
            Call(
                source=name.partition("-")[0],
                started_at=asyncio.get_running_loop().time(),
                user_agent=request.headers.get("user-agent", ""),
            )
        )
        return await self._replies.get(name, answer)(request, body)
