"""Everything the analysis command talks to, behind one httpx transport."""

# Qiita, Zenn, the Worker's internal API and GitHub's token issuer are reproduced as
# docs/design.md 4.1 and 4.6 and docs/api-design.md describe them. The test decides the
# articles and the settings.
#
# A request the design does not name raises and is remembered, because the program
# under test may turn the exception into an ordinary failure. The same holds for a
# request the Worker would refuse (`refused`).
#
# Each identity is accepted for one request only: the design asks for a fresh one
# every time, since the first has expired by the time the results are registered.
#
# All articles, accounts and identities are invented.

# pyright: strict

from __future__ import annotations

import asyncio
import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import TYPE_CHECKING, override

import httpx

from acceptance.article_media_stub import (
    QIITA,
    QIITA_PAGE_SIZE,
    QIITA_USER_ID,
    ZENN,
    ZENN_USERNAME,
    PublishedArticle,
    Reply,
    answer,
)
from acceptance.registered_results import ContractError, Results, read_results

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence

RUN_ID = 12
WORKER_URL = "https://wordcloud.example.test"
ISSUER_URL = "https://issuer.example.test"
AUDIENCE = "tech-blog-wordcloud"
# What Actions hands to a job, and the start of what the issuer gives for it.
PERMISSION = "made-up-permission"
IDENTITY = "made-up-identity"

# The names of the endpoints, for `replies` and `calls`.
FIRST_IDENTITY = "identity-1"
SECOND_IDENTITY = "identity-2"
CONFIG = "config"
RESULTS = "results"
QIITA_LIST = "qiita-list"
ZENN_LIST = "zenn-list"
ZENN_ARTICLE = "zenn-article"

INITIAL_POS = ("名詞", "動詞", "形容詞", "形状詞")


@dataclass(frozen=True)
class DictionaryEntry:
    """A word the owner registered on the admin site."""

    surface: str
    reading: str
    normalized_form: str
    pos: str = "proper"


@dataclass(frozen=True)
class Settings:
    """What the owner set on the admin site; the defaults are the initial values."""

    qiita_user_id: str = QIITA_USER_ID
    zenn_username: str = ZENN_USERNAME
    included_pos: tuple[str, ...] = INITIAL_POS
    excluded_words: tuple[str, ...] = ()
    user_dictionary: tuple[DictionaryEntry, ...] = ()


def qiita_article(
    item_id: str, title: str, html: str, published_at: datetime
) -> PublishedArticle:
    """Write an article on Qiita."""
    url = f"https://qiita.com/{QIITA_USER_ID}/items/{item_id}"
    return PublishedArticle(QIITA, item_id, title, url, published_at, html)


def zenn_article(
    slug: str, title: str, html: str, published_at: datetime
) -> PublishedArticle:
    """Write an article on Zenn."""
    url = f"https://zenn.dev/{ZENN_USERNAME}/articles/{slug}"
    return PublishedArticle(ZENN, slug, title, url, published_at, html)


def _config(settings: Settings) -> dict[str, object]:
    return {
        "qiitaUserId": settings.qiita_user_id,
        "zennUsername": settings.zenn_username,
        "includedPos": settings.included_pos,
        "excludedWords": settings.excluded_words,
        "userDictionary": [
            {
                "surface": entry.surface,
                "reading": entry.reading,
                "normalizedForm": entry.normalized_form,
                "pos": entry.pos,
            }
            for entry in settings.user_dictionary
        ],
    }


def _qiita_item(article: PublishedArticle) -> dict[str, object]:
    return {
        "id": article.source_id,
        "title": article.title,
        "url": article.url,
        "created_at": article.published_at.isoformat(),
        "rendered_body": article.html,
        "private": False,
    }


def _zenn_entry(article: PublishedArticle) -> dict[str, object]:
    return {
        "slug": article.source_id,
        "title": article.title,
        "path": article.url.removeprefix("https://zenn.dev"),
        "published_at": article.published_at.astimezone(UTC).isoformat(
            timespec="milliseconds"
        ),
    }


type _Address = tuple[str, str, tuple[tuple[str, str], ...]]


def _get(url: str, **query: str) -> _Address:
    return "GET", url, tuple(sorted(query.items()))


class AnalysisStub(httpx.AsyncBaseTransport):
    """Answers every request of one analysis; `replies` changes how."""

    def __init__(
        self,
        articles: Sequence[PublishedArticle],
        settings: Settings | None = None,
        *,
        replies: Mapping[str, Reply] | None = None,
        zenn_page_size: int = 20,
        origin: str | None = None,
    ) -> None:
        """Publish the articles in the given order, and keep the settings.

        With an `origin`, the Worker and the issuer are both expected there.
        """
        self.worker_url = origin or WORKER_URL
        issuer = f"{origin or ISSUER_URL}/identity"
        self.environ = {
            "ACTIONS_ID_TOKEN_REQUEST_URL": f"{issuer}?api-version=2.0",
            "ACTIONS_ID_TOKEN_REQUEST_TOKEN": PERMISSION,
        }
        self.calls: list[str] = []
        self.unexpected: list[str] = []
        self.refused: list[str] = []
        self.registered: list[Results] = []
        self._replies = dict(replies or {})
        self._usable: set[str] = set()
        self._issued = 0
        self._identity = (
            "GET",
            issuer,
            (("api-version", "2.0"), ("audience", AUDIENCE)),
        )
        self._registration = ("PUT", f"{self.worker_url}/api/internal/results", ())
        config = _config(settings or Settings())
        self._readable: dict[_Address, tuple[str, object]] = {
            _get(f"{self.worker_url}/api/internal/analysis-config"): (CONFIG, config)
        }
        self._publish_qiita([a for a in articles if a.source == QIITA])
        self._publish_zenn([a for a in articles if a.source == ZENN], zenn_page_size)

    def _publish_qiita(self, articles: list[PublishedArticle]) -> None:
        assert len(articles) < QIITA_PAGE_SIZE, "one page is enough here"
        url = f"https://qiita.com/api/v2/users/{QIITA_USER_ID}/items"
        self._readable[_get(url, page="1", per_page=str(QIITA_PAGE_SIZE))] = (
            QIITA_LIST,
            [_qiita_item(article) for article in articles],
        )

    def _publish_zenn(self, articles: list[PublishedArticle], page_size: int) -> None:
        url = "https://zenn.dev/api/articles"
        # An account without articles still has one, empty, page.
        pages = max(1, -(-len(articles) // page_size))
        for page in range(1, pages + 1):
            listed = articles[(page - 1) * page_size : page * page_size]
            address = _get(url, username=ZENN_USERNAME, order="latest", page=str(page))
            self._readable[address] = (
                ZENN_LIST,
                {
                    "articles": [_zenn_entry(article) for article in listed],
                    "next_page": page + 1 if page < pages else None,
                },
            )
        for article in articles:
            self._readable[_get(f"{url}/{article.source_id}")] = (
                ZENN_ARTICLE,
                {"article": {**_zenn_entry(article), "body_html": article.html}},
            )

    async def _reply(
        self, name: str, request: httpx.Request, payload: object
    ) -> httpx.Response:
        self.calls.append(name)
        reply = self._replies.get(name, answer)
        return await reply(request, json.dumps(payload).encode())

    @override
    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Answer a request of the design, and fail any other."""
        url = str(request.url.copy_with(query=None))
        query = tuple(sorted(request.url.params.multi_items()))
        address = (request.method, url, query)
        if address == self._identity:
            return await self._issue(request)
        if url.startswith(f"{self.worker_url}/") and not self._is_identified(request):
            return httpx.Response(401)
        if address == self._registration:
            return await self._register(request)
        if address in self._readable:
            name, payload = self._readable[address]
            return await self._reply(name, request, payload)
        self.unexpected.append(f"{request.method} {request.url}")
        message = f"unexpected request: {self.unexpected[-1]}"
        raise AssertionError(message)

    async def _issue(self, request: httpx.Request) -> httpx.Response:
        if request.headers.get("authorization") != f"Bearer {PERMISSION}":
            self.refused.append("the issuer was asked without the job's permission")
            return httpx.Response(401)
        self._issued += 1
        identity = f"{IDENTITY}-{self._issued}"
        self._usable.add(identity)
        return await self._reply(
            f"identity-{self._issued}", request, {"count": 1, "value": identity}
        )

    def _is_identified(self, request: httpx.Request) -> bool:
        kind, _, identity = request.headers.get("authorization", "").partition(" ")
        if kind == "Bearer" and identity in self._usable:
            self._usable.remove(identity)
            return True
        self.refused.append(
            f"{request.method} {request.url} without an identity of its own"
        )
        return False

    async def _register(self, request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        try:
            self.registered.append(read_results(body, RUN_ID))
        except ContractError as error:
            self.refused.append(str(error))
            return httpx.Response(400)
        self.calls.append(RESULTS)
        reply = self._replies.get(RESULTS)
        return await reply(request, b"") if reply else httpx.Response(204)


@contextmanager
def served_on_loopback(
    settings: Settings, replies: Mapping[str, Reply] | None = None
) -> Generator[AnalysisStub]:
    """Serve the Worker and the issuer on this machine, for a separate process."""
    stubs: list[AnalysisStub] = []

    class Handler(BaseHTTPRequestHandler):
        """Passes each request on to the stub."""

        def _pass_on(self) -> None:
            (stub,) = stubs
            length = int(self.headers.get("content-length", "0"))
            request = httpx.Request(
                self.command,
                f"{stub.worker_url}{self.path}",
                headers=list(self.headers.items()),
                content=self.rfile.read(length),
            )
            try:
                response = asyncio.run(stub.handle_async_request(request))
            except AssertionError:
                response = httpx.Response(500)
            self.send_response(response.status_code)
            self.send_header("content-length", str(len(response.content)))
            self.end_headers()
            self.wfile.write(response.content)

        def do_GET(self) -> None:
            self._pass_on()

        def do_PUT(self) -> None:
            self._pass_on()

        @override
        def log_message(self, format: str, *args: object) -> None:
            """Keep the test's own output empty."""

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        stubs.append(AnalysisStub((), settings, replies=replies, origin=origin))
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield stubs[0]
        finally:
            server.shutdown()
            thread.join()
