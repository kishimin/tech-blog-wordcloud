"""Stand-ins for Qiita and Zenn that answer an httpx client without a network."""

# Every endpoint is registered by its URL and query; a request that nothing was
# registered for raises and is remembered, because the program under test may turn
# the exception into "this medium failed".
#
# Like the real transport, the stand-in honours the read timeout httpx passes with
# a request. Otherwise httpx's default of 5 seconds would go unnoticed here and cut
# off a slow but acceptable response in production.
#
# All articles are invented.

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import httpx

from tech_blog_wordcloud.articles import Accounts, Fetched, fetch_articles
from tests.fast_forward_clock import run_fast_forward

type Reply = Callable[[httpx.Request], Awaitable[httpx.Response]]
type _Address = tuple[str, tuple[tuple[str, str], ...]]

QIITA_HOST = "qiita.com"
ZENN_HOST = "zenn.dev"
QIITA_USER = "kitchen-notes"
ZENN_USER = "garden-notes"
QIITA_PAGE_SIZE = 100
USER_AGENT = "tech-blog-wordcloud (+https://github.com/kishimin/tech-blog-wordcloud)"


@dataclass(frozen=True)
class Seen:
    """One request the program sent, with the loop's time when it started."""

    method: str
    url: str
    query: dict[str, str]
    user_agent: str
    started_at: float
    # The limits httpx passed with the request: connect, read, write and pool.
    timeouts: dict[str, float | None]

    @property
    def host(self) -> str:
        """Return the medium the request went to."""
        return httpx.URL(self.url).host


# --- ways to answer


def json_reply(payload: object, status: int = 200) -> Reply:
    """Answer with the payload as JSON."""
    return bytes_reply(json.dumps(payload).encode(), status)


def bytes_reply(content: bytes, status: int = 200) -> Reply:
    """Answer with the bytes, which need not be JSON."""

    async def reply(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            status, headers={"content-type": "application/json"}, content=content
        )

    return reply


def redirect_reply(location: str, status: int = 302) -> Reply:
    """Answer that the page has moved, the way a medium would."""

    async def reply(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, headers={"location": location})

    return reply


def failing_reply(error: Exception) -> Reply:
    """Fail the way the transport does, or the way a bug does."""

    async def reply(_request: httpx.Request) -> httpx.Response:
        raise error

    return reply


def connection_refused() -> Reply:
    """Fail the way httpx does when no connection can be made."""

    async def reply(request: httpx.Request) -> httpx.Response:
        message = "connection refused"
        raise httpx.ConnectError(message, request=request)

    return reply


def broken_body_reply(error: Exception) -> Reply:
    """Answer 200, send a part of the body, then fail the way a lost connection does."""

    async def reply(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=_Broken(error))

    return reply


class _Broken(httpx.AsyncByteStream):
    """Sends the start of a body and then raises."""

    def __init__(self, error: Exception) -> None:
        self._error = error

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b'{"articles": ['
        raise self._error


async def _wait_for_bytes(request: httpx.Request, seconds: float) -> None:
    limit: float | None = request.extensions.get("timeout", {}).get("read")
    if limit is not None and seconds > limit:
        await asyncio.sleep(limit)
        message = f"no bytes within the client's read timeout of {limit} s"
        raise httpx.ReadTimeout(message, request=request)
    await asyncio.sleep(seconds)


def slow_reply(payload: object, *, silent: float, trickling: int = 0) -> Reply:
    """Stay silent, then answer; with `trickling`, send the body piece by piece."""
    body = json.dumps(payload).encode()

    async def reply(request: httpx.Request) -> httpx.Response:
        await _wait_for_bytes(request, silent)
        if not trickling:
            return httpx.Response(200, content=body)
        return httpx.Response(200, stream=_Trickle(request, body, trickling))

    return reply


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


# --- the media


class FakeMedia(httpx.AsyncBaseTransport):
    """Both media behind one transport."""

    def __init__(self) -> None:
        """Start with no endpoint, so that every request is unexpected."""
        self.seen: list[Seen] = []
        self.unexpected: list[str] = []
        self._endpoints: dict[_Address, Reply] = {}

    def serve(self, url: str, payload: object, **query: str) -> None:
        """Answer the endpoint with the payload as JSON."""
        self.answer(url, json_reply(payload), **query)

    def answer(self, url: str, reply: Reply, **query: str) -> None:
        """Answer the endpoint in the given way."""
        self._endpoints[(url, tuple(sorted(query.items())))] = reply

    def requests_to(self, host: str) -> list[Seen]:
        """Return what was sent to one medium, in the order it started."""
        return [seen for seen in self.seen if seen.host == host]

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Answer a registered request, and fail any other."""
        url = str(request.url.copy_with(query=None))
        query = dict(request.url.params.multi_items())
        self.seen.append(
            Seen(
                method=request.method,
                url=url,
                query=query,
                user_agent=request.headers.get("user-agent", ""),
                started_at=asyncio.get_running_loop().time(),
                timeouts=dict(request.extensions.get("timeout", {})),
            )
        )
        reply = self._endpoints.get((url, tuple(sorted(query.items()))))
        if request.method != "GET" or reply is None:
            self.unexpected.append(f"{request.method} {request.url}")
            message = f"unexpected request: {self.unexpected[-1]}"
            raise AssertionError(message)
        return await reply(request)


def fetch(
    media: FakeMedia, *, qiita_user_id: str = "", zenn_username: str = ""
) -> Fetched:
    """Fetch the accounts from the stand-in media, on the clock that jumps."""
    accounts = Accounts(qiita_user_id=qiita_user_id, zenn_username=zenn_username)
    return run_fast_forward(fetch_articles(accounts, transport=media))


# --- what the media publish


def qiita_items_url(user_id: str = QIITA_USER) -> str:
    """Return the address of a user's list of articles, without its query."""
    return f"https://{QIITA_HOST}/api/v2/users/{user_id}/items"


def qiita_item(item_id: str, **changes: object) -> dict[str, object]:
    """Return one article as Qiita lists it; `changes` replace or add fields."""
    item: dict[str, object] = {
        "id": item_id,
        "title": f"台所の記録 {item_id}",
        "url": f"https://{QIITA_HOST}/{QIITA_USER}/items/{item_id}",
        "created_at": "2026-01-05T08:30:00+09:00",
        "rendered_body": f"<p>{item_id} の煮込み</p>\n",
        "private": False,
        # Not used: the design asks for created_at.
        "updated_at": "2027-02-06T09:30:00+09:00",
        "body": "markdown",
        "user": {"id": QIITA_USER},
    }
    return item | changes


def serve_qiita(media: FakeMedia, *pages: list[dict[str, object]]) -> None:
    """Serve the pages of a user's articles, page 1 first."""
    for number, items in enumerate(pages, start=1):
        media.serve(
            qiita_items_url(), items, page=str(number), per_page=str(QIITA_PAGE_SIZE)
        )


def zenn_list_url() -> str:
    """Return the address of the list of articles, without its query."""
    return f"https://{ZENN_HOST}/api/articles"


def zenn_entry(slug: str, /, **changes: object) -> dict[str, object]:
    """Return one article as Zenn lists it; `changes` replace or add fields."""
    entry: dict[str, object] = {
        "slug": slug,
        "title": f"庭の記録 {slug}",
        "path": f"/{ZENN_USER}/articles/{slug}",
        "published_at": "2026-03-01T21:15:30.250+09:00",
        # Not used by the program.
        "id": 70000,
        "body_updated_at": "2027-04-02T10:00:00.000+09:00",
        "user": {"username": ZENN_USER},
    }
    return entry | changes


def zenn_body(html: str, **changes: object) -> dict[str, object]:
    """Return the answer that holds the body of one article."""
    return {"article": {"body_html": html, "slug": "ignored"} | changes}


def serve_zenn(
    media: FakeMedia,
    *pages: list[dict[str, object]],
    username: str = ZENN_USER,
) -> None:
    """Serve the pages of a user's articles, each with the next page after it.

    The body of every article is `<p>{slug} の苗</p>`.
    """
    for number, entries in enumerate(pages, start=1):
        media.serve(
            zenn_list_url(),
            {
                "articles": entries,
                "next_page": number + 1 if number < len(pages) else None,
            },
            username=username,
            order="latest",
            page=str(number),
        )
        for entry in entries:
            slug = entry["slug"]
            assert isinstance(slug, str)
            media.serve(f"{zenn_list_url()}/{slug}", zenn_body(f"<p>{slug} の苗</p>"))
