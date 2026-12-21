"""The Worker, the issuer of identities, and the media, on a port of this machine."""

# The internal API answers as docs/api-design.md says, with the authentication of
# docs/design.md 4.6: every request needs an identity of its own, issued for the
# audience `tech-blog-wordcloud`. What it would refuse is refused here and remembered.
#
# Every request is written down in one list, in the order it arrived, together with
# the calls the stand-in of uv reports and the steps the job starts. "Before the claim"
# and "after the analysis" are read from that order.
#
# Whatever the other sides say carries a mark that no program would write by itself,
# in the body and in a header, so that a log that repeats an answer is recognised.
#
# All articles, accounts and identities are invented.

# pyright: strict

from __future__ import annotations

import asyncio
import json
import re
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from typing import TYPE_CHECKING, cast, override
from urllib.parse import parse_qs, urlsplit

import httpx

from acceptance.analysis_stub import (
    AUDIENCE,
    INITIAL_POS,
    AnalysisStub,
    qiita_article,
)
from acceptance.article_media_stub import QIITA_USER_ID
from acceptance.media_on_loopback import ELSEWHERE
from acceptance.registered_results import ContractError, Results, read_results
from acceptance.uv_stand_in import INSTALLS, REPORT_PATH, RUNS

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping

    from acceptance.local_actions import Value

PERMISSION = "made-up-permission-of-the-job"
IDENTITY = "made-up-identity"
ANSWER_MARK = "made-up-answer-of-the-other-side"
HEADER_MARK = "made-up-header-of-the-other-side"
REASONS = ("manual", "settings")

ARTICLE = qiita_article(
    "qa01",
    "雲海の記録",
    "<p>雲海を眺める。</p><p>猫も眺める。</p>",
    datetime(2026, 4, 1, 9, 0, tzinfo=timezone(timedelta(hours=9))),
)
# What the article says, and the words that are counted in it.
ARTICLE_TEXTS = (ARTICLE.title, "雲海", "眺める", "猫")

# The names of the endpoints, for `Scenario.replies` and `Request.name`.
ISSUER = "identity"
CLAIM = "claim"
FINISH = "finish"
CONFIG = "analysis-config"
RESULTS = "results"
MEDIA = "media"
MOVED = "moved"
UNKNOWN = "unknown"

OK = 200
NO_CONTENT = 204
FOUND = 302
BAD_REQUEST = 400
UNAUTHORIZED = 401
NOT_FOUND = 404
CONFLICT = 409
SERVER_ERROR = 500
# Instead of a status: the connection is closed without an answer.
DROPPED = 0
# Instead of an exit code: the program does not end.
HANGS = -1

_API = "/api/internal/"
_FINISH_PATH = re.compile(re.escape(_API) + r"analysis-runs/([^/]+)/finish")


@dataclass(frozen=True)
class Scenario:
    """How the other sides behave during one run of the job."""

    # The run that `claim` hands out, or None when there is nothing to analyze.
    run_id: int | None = 4711
    # Statuses the named endpoints give instead of doing what they are asked.
    replies: tuple[tuple[str, int], ...] = ()
    # The exit codes of `uv sync` and of the analysis; None runs the real analysis.
    installing: int = 0
    analysis: int | None = 0
    # The issuer refuses from the start, or once the analysis has been started.
    no_identity: bool = False
    no_identity_after_analysis: bool = False
    # What started the workflow.
    event: str = "schedule"


@dataclass
class Request:
    """A request the job sent, and what was made of it."""

    name: str
    line: str
    body: bytes = b""
    # The identity it was sent with, or the one it was answered with.
    identity: str = ""
    # The run a `finish` names, and the status it reports.
    run_id: str = ""
    status: str = ""


@dataclass(frozen=True)
class UvCall:
    """A call of uv, or of a program inside the environment it made."""

    kind: str
    arguments: tuple[str, ...]

    @property
    def is_analysis(self) -> bool:
        """Whether this is the command of docs/design.md 4.6."""
        return (
            self.kind == RUNS
            and "tech_blog_wordcloud" in self.arguments
            and "analyze" in self.arguments
        )


@dataclass(frozen=True)
class _Answer:
    status: int
    payload: object = None
    location: str = ""


def _error(code: str) -> dict[str, object]:
    return {"error": {"code": code, "message": ANSWER_MARK}}


class LoopbackWorker:
    """Answers for one scenario, and remembers what it was asked."""

    def __init__(self, scenario: Scenario, origin: str) -> None:
        """Take the behaviour, and the address this is served at."""
        self.scenario = scenario
        self.origin = origin
        self.events: list[object] = []
        self.refused: list[str] = []
        self.registered: list[Results] = []
        self.identities: list[str] = []
        self.hanging = Event()
        self.ended = Event()
        self._usable: set[str] = set()
        self._in_progress: int | None = None
        self._replies = dict(scenario.replies)
        self._media = AnalysisStub([ARTICLE])

    @property
    def issuer_variables(self) -> dict[str, str]:
        """The variables that Actions gives a job with `id-token: write`."""
        return {
            "ACTIONS_ID_TOKEN_REQUEST_URL": f"{self.origin}/identity?api-version=2.0",
            "ACTIONS_ID_TOKEN_REQUEST_TOKEN": PERMISSION,
        }

    @property
    def requests(self) -> list[Request]:
        """The requests, in the order they arrived."""
        return [event for event in self.events if isinstance(event, Request)]

    def asked(self, name: str) -> list[Request]:
        """Return the requests to one endpoint."""
        return [request for request in self.requests if request.name == name]

    @property
    def uv_calls(self) -> list[UvCall]:
        """The calls of uv, in their order."""
        return [event for event in self.events if isinstance(event, UvCall)]

    # --- the stand-in of uv

    def _report(self, body: bytes) -> _Answer:
        reported = cast("dict[str, Value]", json.loads(body))
        words = cast("list[str]", reported["arguments"])
        call = UvCall(str(reported["kind"]), tuple(words))
        self.events.append(call)
        code: int | None = None
        if call.is_analysis:
            code = self.scenario.analysis
        elif call.kind == INSTALLS and self.scenario.installing:
            code = self.scenario.installing
        if code == HANGS:
            self.hanging.set()
            self.ended.wait()
            return _Answer(DROPPED)
        return _Answer(OK, {"exit": code})

    # --- the issuer

    def _issue(self, request: Request, headers: Mapping[str, str]) -> _Answer:
        self.events.append(request)
        if headers.get("authorization", "").lower() != f"bearer {PERMISSION}":
            self.refused.append("the issuer was asked without the job's permission")
            return _Answer(UNAUTHORIZED, _error("unauthorized"))
        analyzed = any(call.is_analysis for call in self.uv_calls)
        if self.scenario.no_identity or (
            self.scenario.no_identity_after_analysis and analyzed
        ):
            return _Answer(SERVER_ERROR, _error("internal_error"))
        audience = parse_qs(urlsplit(request.line.split(" ")[1]).query).get("audience")
        request.identity = f"{IDENTITY}-{len(self.identities) + 1}"
        self.identities.append(request.identity)
        if audience == [AUDIENCE]:
            self._usable.add(request.identity)
        else:
            self.refused.append(f"an identity was asked for the audience {audience}")
        return _Answer(OK, {"count": 1, "value": request.identity})

    # --- the internal API

    def _is_identified(self, request: Request, headers: Mapping[str, str]) -> bool:
        kind, _, request.identity = headers.get("authorization", "").partition(" ")
        if kind.lower() == "bearer" and request.identity in self._usable:
            self._usable.remove(request.identity)
            return True
        self.refused.append(f"{request.line} without an identity of its own")
        return False

    def _claim_body(self) -> dict[str, object]:
        # A field the workflow has no use for, so that repeating the answer shows.
        return {"runId": self.scenario.run_id, "reasons": REASONS, "note": ANSWER_MARK}

    def _claim(self, request: Request) -> _Answer:
        try:
            url = json.loads(request.body)["githubRunUrl"]
        except (ValueError, KeyError, TypeError):
            url = None
        if not isinstance(url, str) or not url.startswith("https://"):
            self.refused.append("claim without the URL of the run")
            return _Answer(BAD_REQUEST, _error("validation_failed"))
        if self.scenario.run_id is None:
            return _Answer(NO_CONTENT)
        self._in_progress = self.scenario.run_id
        return _Answer(OK, self._claim_body())

    def _finish(self, request: Request) -> _Answer:
        try:
            request.status = str(json.loads(request.body)["status"])
        except (ValueError, KeyError, TypeError):
            request.status = ""
        if request.status not in {"success", "failure"}:
            self.refused.append(f"finish with the status {request.status!r}")
            return _Answer(BAD_REQUEST, _error("validation_failed"))
        if request.run_id != str(self._in_progress):
            self.refused.append(f"finish of {request.run_id}, which is not in progress")
            return _Answer(CONFLICT, _error("conflict"))
        return _Answer(NO_CONTENT)

    def _config(self) -> _Answer:
        return _Answer(
            OK,
            {
                "qiitaUserId": QIITA_USER_ID,
                "zennUsername": "",
                "includedPos": INITIAL_POS,
                "excludedWords": [ANSWER_MARK],
                "userDictionary": [],
            },
        )

    def _register(self, request: Request) -> _Answer:
        try:
            self.registered.append(
                read_results(request.body, self.scenario.run_id or 0)
            )
        except ContractError as error:
            self.refused.append(str(error))
            return _Answer(BAD_REQUEST, _error("validation_failed"))
        return _Answer(NO_CONTENT)

    def _reply_instead(self, request: Request) -> _Answer:
        """Fail as the scenario says, with a body that would be right otherwise."""
        body = self._claim_body() if request.name == CLAIM else {}
        return _Answer(
            self._replies[request.name],
            {**body, **_error("internal_error")},
            f"{self.origin}/moved/{request.name}",
        )

    def _moved(self, name: str) -> _Answer:
        if name == CLAIM:
            return _Answer(OK, self._claim_body())
        return _Answer(NO_CONTENT)

    # --- the media

    def _elsewhere(self, method: str, target: str) -> _Answer:
        url = f"https://{target.removeprefix(ELSEWHERE)}"
        try:
            response = asyncio.run(
                self._media.handle_async_request(httpx.Request(method, url))
            )
        except AssertionError as error:
            self.refused.append(str(error))
            return _Answer(NOT_FOUND)
        return _Answer(response.status_code, response.json())

    def answer(
        self, method: str, target: str, headers: Mapping[str, str], body: bytes
    ) -> _Answer:
        """Answer one request."""
        path = urlsplit(target).path
        line = f"{method} {target}"
        if path == REPORT_PATH:
            return self._report(body)
        if (method, path) == ("GET", "/identity"):
            return self._issue(Request(ISSUER, line), headers)
        if path.startswith("/moved/"):
            self.events.append(Request(MOVED, line))
            return self._moved(path.removeprefix("/moved/"))
        if path.startswith(ELSEWHERE):
            self.events.append(Request(MEDIA, line))
            return self._elsewhere(method, target)
        return self._internal(Request(UNKNOWN, line, body), method, path, headers)

    def _internal(
        self, request: Request, method: str, path: str, headers: Mapping[str, str]
    ) -> _Answer:
        finishing = _FINISH_PATH.fullmatch(path)
        endpoints = {
            ("POST", f"{_API}analysis-runs/claim"): CLAIM,
            ("GET", f"{_API}analysis-config"): CONFIG,
            ("PUT", f"{_API}results"): RESULTS,
        }
        request.name = endpoints.get((method, path), UNKNOWN)
        if method == "POST" and finishing is not None:
            request.name = FINISH
            request.run_id = finishing.group(1)
        self.events.append(request)
        if request.name == UNKNOWN:
            self.refused.append(f"{request.line} is not in the design")
            return _Answer(NOT_FOUND, _error("not_found"))
        if not self._is_identified(request, headers):
            return _Answer(UNAUTHORIZED, _error("unauthorized"))
        normal = {
            CLAIM: lambda: self._claim(request),
            FINISH: lambda: self._finish(request),
            CONFIG: self._config,
            RESULTS: lambda: self._register(request),
        }[request.name]()
        if request.name in self._replies:
            return self._reply_instead(request)
        return normal


class _QuietServer(ThreadingHTTPServer):
    @override
    def handle_error(self, request: object, client_address: object) -> None:
        """Say nothing about a program that was ended while it was waiting."""


@contextmanager
def serve(scenario: Scenario) -> Generator[LoopbackWorker]:
    """Serve one scenario on a free port."""
    workers: list[LoopbackWorker] = []

    class Handler(BaseHTTPRequestHandler):
        """Passes each request on to the worker."""

        def _pass_on(self) -> None:
            (worker,) = workers
            length = int(self.headers.get("content-length", "0"))
            headers = {name.lower(): value for name, value in self.headers.items()}
            answer = worker.answer(
                self.command, self.path, headers, self.rfile.read(length)
            )
            if answer.status == DROPPED:
                self.close_connection = True
                return
            body = (
                b"" if answer.payload is None else json.dumps(answer.payload).encode()
            )
            self.send_response(answer.status)
            self.send_header("x-note", HEADER_MARK)
            if answer.status == FOUND:
                self.send_header("location", answer.location)
            if answer.status != NO_CONTENT:
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(body)))
            self.end_headers()
            if answer.status != NO_CONTENT:
                self.wfile.write(body)

        def do_GET(self) -> None:
            self._pass_on()

        def do_POST(self) -> None:
            self._pass_on()

        def do_PUT(self) -> None:
            self._pass_on()

        @override
        def log_message(self, format: str, *args: object) -> None:
            """Keep the test's own output empty."""

    with _QuietServer(("127.0.0.1", 0), Handler) as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        workers.append(LoopbackWorker(scenario, origin))
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            yield workers[0]
        finally:
            workers[0].ended.set()
            server.shutdown()
            thread.join()
