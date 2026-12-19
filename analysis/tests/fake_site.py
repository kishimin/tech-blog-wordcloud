"""The Worker, the token issuer, Qiita and Zenn behind one httpx transport."""

# Only what the analysis asks for is answered. Anything else raises, so that a request
# the design does not know cannot pass unnoticed. Every article and account is made up.

import json
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import cast

import httpx

WORKER = "https://wordcloud.example.test"
ISSUER = "https://issuer.example.test/job-7f3a/idtoken?api-version=2.0"
PERMISSION = "made-up-permission"
ENVIRON = {
    "ACTIONS_ID_TOKEN_REQUEST_URL": ISSUER,
    "ACTIONS_ID_TOKEN_REQUEST_TOKEN": PERMISSION,
}
QIITA_USER = "kitchen-notes"
ZENN_USER = "garden-notes"
MOMENT = datetime(2025, 4, 1, 9, 0, tzinfo=UTC)

type Answer = Callable[[httpx.Request], Awaitable[httpx.Response]]


def settings(
    *,
    qiita: str = QIITA_USER,
    zenn: str = ZENN_USER,
    included_pos: tuple[str, ...] = ("名詞", "動詞"),
    excluded_words: tuple[str, ...] = (),
    user_dictionary: tuple[dict[str, str], ...] = (),
) -> dict[str, object]:
    """Return the answer of `GET /api/internal/analysis-config`."""
    return {
        "qiitaUserId": qiita,
        "zennUsername": zenn,
        "includedPos": list(included_pos),
        "excludedWords": list(excluded_words),
        "userDictionary": list(user_dictionary),
    }


def answer_with(status: int) -> Answer:
    """Answer with another status and a body that must not be quoted."""

    async def answer(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, content=b"SECRET-BODY")

    return answer


def raise_error(error: Exception) -> Answer:
    """Fail the way a bug of the program would, not the way a network does."""

    async def answer(_request: httpx.Request) -> httpx.Response:
        raise error

    return answer


def articles_of(body: dict[str, object]) -> list[dict[str, object]]:
    """Return the `articles` of a registered body."""
    return cast("list[dict[str, object]]", body["articles"])


def units_of(body: dict[str, object]) -> list[dict[str, object]]:
    """Return the `units` of a registered body."""
    return cast("list[dict[str, object]]", body["units"])


class Site(httpx.AsyncBaseTransport):
    """Everything the analysis talks to; `replies` changes how a part answers."""

    def __init__(
        self,
        *,
        config: dict[str, object] | None = None,
        qiita: dict[str, str] | None = None,
        zenn: dict[str, str] | None = None,
        replies: dict[str, Answer] | None = None,
    ) -> None:
        """Publish titles mapped to the HTML of the articles of each medium."""
        self.requests: list[httpx.Request] = []
        self.registered: list[dict[str, object]] = []
        self._config = settings() if config is None else config
        self._qiita = qiita or {}
        self._zenn = zenn or {}
        self._replies = replies or {}
        self._issued = 0

    def names(self) -> list[str]:
        """Return what was asked for, as the keys of `replies` name it."""
        return [self._name_of(request) for request in self.requests]

    @staticmethod
    def _name_of(request: httpx.Request) -> str:
        host, path = request.url.host, request.url.path
        names = {
            "issuer.example.test": "issuer",
            "qiita.com": "qiita",
            "zenn.dev": "zenn-list" if path == "/api/articles" else "zenn-article",
        }
        if host in names:
            return names[host]
        parts = {
            f"{WORKER}/api/internal/analysis-config": "config",
            f"{WORKER}/api/internal/results": "results",
        }
        return parts[str(request.url)]

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        """Answer a request of the design, and fail any other."""
        self.requests.append(request)
        name = self._name_of(request)
        if name in self._replies:
            return await self._replies[name](request)
        if name == "results":
            self.registered.append(json.loads(request.content))
            return httpx.Response(204)
        if name == "issuer":
            self._issued += 1
            return httpx.Response(200, json={"value": f"identity-{self._issued}"})
        answers: dict[str, Callable[[httpx.Request], object]] = {
            "config": lambda _request: self._config,
            "qiita": lambda _request: self._qiita_items(),
            "zenn-list": lambda _request: self._zenn_list(),
            "zenn-article": self._zenn_article,
        }
        return httpx.Response(200, json=answers[name](request))

    def _qiita_items(self) -> list[dict[str, object]]:
        return [
            {
                "id": f"q{number}",
                "title": title,
                "url": f"https://qiita.com/{QIITA_USER}/items/q{number}",
                "created_at": MOMENT.isoformat(),
                "rendered_body": html,
                "private": False,
            }
            for number, (title, html) in enumerate(self._qiita.items())
        ]

    def _zenn_list(self) -> dict[str, object]:
        return {
            "articles": [
                {
                    "slug": f"z{number}",
                    "title": title,
                    "path": f"/{ZENN_USER}/articles/z{number}",
                    "published_at": MOMENT.isoformat(),
                }
                for number, title in enumerate(self._zenn)
            ],
            "next_page": None,
        }

    def _zenn_article(self, request: httpx.Request) -> dict[str, object]:
        number = int(request.url.path.rsplit("/z", maxsplit=1)[1])
        title, html = list(self._zenn.items())[number]
        return {"article": {"title": title, "body_html": html}}
