"""Ask the Worker for the settings and send it the results (docs/design.md 4.6)."""

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping

import httpx
import pytest

from tech_blog_wordcloud.bounded_request import RequestFailedError
from tech_blog_wordcloud.worker_api import WorkerClient
from tests.fast_forward_clock import run_fast_forward

WORKER = "https://wordcloud.example.test"
CONFIG_URL = f"{WORKER}/api/internal/analysis-config"
RESULTS_URL = f"{WORKER}/api/internal/results"
# A path and a query like the ones of Actions' issuer, whose parts name the job.
ISSUER_PATH = "/job-7f3a/idtoken"
ISSUER = f"https://issuer.example.test{ISSUER_PATH}?api-version=2.0"
PERMISSION = "made-up-permission"
ISSUER_HOST = "https://issuer.example.test"
REFUSED = "the request failed: ConnectError"
TIMED_OUT = "the request failed: TimeoutError"
GARBLED = "the request failed: RemoteProtocolError"
NO_IDENTITY = "the answer holds no identity"
ENVIRON = {
    "ACTIONS_ID_TOKEN_REQUEST_URL": ISSUER,
    "ACTIONS_ID_TOKEN_REQUEST_TOKEN": PERMISSION,
}
CONFIG = {
    "qiitaUserId": "kitchen-notes",
    "zennUsername": "",
    "includedPos": ["名詞"],
    "excludedWords": [],
    "userDictionary": [],
}
BODY: dict[str, object] = {"runId": 12, "units": [{"label": "全記事"}]}

type Answer = Callable[[httpx.Request], Awaitable[httpx.Response]]


def _json(payload: object, status: int = 200) -> Answer:
    async def answer(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload)

    return answer


def _status(status: int) -> Answer:
    async def answer(request: httpx.Request) -> httpx.Response:
        headers = {"location": f"{request.url}/moved"} if status == 302 else {}
        return httpx.Response(status, headers=headers, content=b"SECRET-BODY")

    return answer


def _after(seconds: float, then: Answer) -> Answer:
    async def answer(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(seconds)
        return await then(request)

    return answer


async def _refused(request: httpx.Request) -> httpx.Response:
    message = "connection refused"
    raise httpx.ConnectError(message, request=request)


async def _garbled(request: httpx.Request) -> httpx.Response:
    # What httpx says about an answer that is not HTTP quotes the answer.
    message = "illegal status line: bytearray(b'SECRET-BODY')"
    raise httpx.RemoteProtocolError(message, request=request)


class World:
    """The issuer and the Worker, which remember what they were asked."""

    def __init__(
        self,
        *,
        config: Answer | None = None,
        results: Answer | None = None,
        issuer: Answer | None = None,
    ) -> None:
        """Answer well unless told how not to."""
        self.requests: list[httpx.Request] = []
        self._issued = 0
        self._config = config or _json(CONFIG)
        self._results = results or _status(204)
        self._issuer = issuer

    async def handle(self, request: httpx.Request) -> httpx.Response:
        """Route the request to the one that answers it."""
        self.requests.append(request)
        if request.url.host == "issuer.example.test":
            return await self._issue(request)
        if request.url.path == "/api/internal/analysis-config":
            return await self._config(request)
        if request.url.path == "/api/internal/results":
            return await self._results(request)
        message = f"unexpected request: {request.method} {request.url}"
        raise AssertionError(message)

    async def _issue(self, request: httpx.Request) -> httpx.Response:
        if self._issuer is not None:
            return await self._issuer(request)
        self._issued += 1
        return httpx.Response(
            200, json={"count": 1, "value": f"identity-{self._issued}"}
        )

    def to(self, host: str) -> list[httpx.Request]:
        """Return the requests that were sent to the host."""
        return [request for request in self.requests if request.url.host == host]


def _ask[T](
    world: World,
    action: Callable[[WorkerClient], Awaitable[T]],
    *,
    environ: Mapping[str, str] = ENVIRON,
    worker_url: str = WORKER,
) -> T:
    async def run() -> T:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(world.handle), timeout=httpx.Timeout(None)
        ) as client:
            return await action(WorkerClient(client, worker_url, environ))

    return run_fast_forward(run())


# --- the settings


def test_the_settings_are_asked_for_with_an_identity_the_issuer_gave() -> None:
    """The issuer is asked in the job's name, for the audience of the Worker."""
    world = World()

    config = _ask(world, lambda worker: worker.analysis_config())

    assert config.qiita_user_id == "kitchen-notes"
    issuer_request, worker_request = world.requests
    assert issuer_request.method == "GET"
    assert dict(issuer_request.url.params) == {
        "api-version": "2.0",
        "audience": "tech-blog-wordcloud",
    }
    assert issuer_request.url.path == ISSUER_PATH
    assert issuer_request.headers["authorization"] == f"Bearer {PERMISSION}"
    assert worker_request.method == "GET"
    assert str(worker_request.url) == CONFIG_URL
    assert worker_request.headers["authorization"] == "Bearer identity-1"


def test_a_slash_at_the_end_of_the_address_of_the_worker_changes_nothing() -> None:
    """The address comes from a command line."""
    world = World()

    _ask(world, lambda worker: worker.analysis_config(), worker_url=f"{WORKER}/")

    assert str(world.requests[1].url) == CONFIG_URL


def test_settings_that_are_not_json_fail_without_quoting_the_answer() -> None:
    """The answer may be a page of an error, which is not written down."""

    async def page(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<html>SECRET-BODY</html>")

    with pytest.raises(RequestFailedError) as error:
        _ask(World(config=page), lambda worker: worker.analysis_config())

    assert str(error.value) == f"GET {CONFIG_URL}: the answer is not JSON"


def test_the_settings_of_another_shape_fail_naming_the_field() -> None:
    """The failure is an expected one, like a refusal of the Worker."""
    world = World(config=_json({**CONFIG, "includedPos": "名詞"}))

    with pytest.raises(RequestFailedError) as error:
        _ask(world, lambda worker: worker.analysis_config())

    assert str(error.value) == f"GET {CONFIG_URL}: includedPos should be an array"


# --- the results


def test_the_results_are_put_as_json_with_an_identity_of_their_own() -> None:
    """The body is the one given, and the identity is not the one of the settings."""
    world = World()

    async def both(worker: WorkerClient) -> None:
        await worker.analysis_config()
        await worker.register(BODY)

    _ask(world, both)

    issuer_requests = world.to("issuer.example.test")
    assert len(issuer_requests) == 2
    request = world.requests[-1]
    assert (request.method, str(request.url)) == ("PUT", RESULTS_URL)
    assert request.headers["authorization"] == "Bearer identity-2"
    assert json.loads(request.content) == BODY


@pytest.mark.parametrize("status", [200, 204])
def test_the_results_are_accepted_with_200_and_with_204(status: int) -> None:
    """Both mean that the Worker has them."""
    world = World(results=_status(status))

    _ask(world, lambda worker: worker.register(BODY))

    (request,) = world.to("wordcloud.example.test")
    assert json.loads(request.content) == BODY


# --- failures


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        pytest.param(_status(302), "unexpected status 302", id="redirect"),
        pytest.param(_status(401), "unexpected status 401", id="unauthorized"),
        pytest.param(_status(409), "unexpected status 409", id="conflict"),
        pytest.param(_status(500), "unexpected status 500", id="server-error"),
        pytest.param(_refused, REFUSED, id="no-connection"),
        pytest.param(_garbled, GARBLED, id="not-http"),
        pytest.param(_after(60.1, _status(204)), TIMED_OUT, id="silent-too-long"),
    ],
)
def test_the_results_that_are_not_accepted_fail_with_the_reason_and_the_address(
    answer: Answer, reason: str
) -> None:
    """One attempt, no redirect followed, and nothing the Worker said is quoted."""
    world = World(results=answer)

    with pytest.raises(RequestFailedError) as error:
        _ask(world, lambda worker: worker.register(BODY))

    assert str(error.value) == f"PUT {RESULTS_URL}: {reason}"
    assert len(world.to("wordcloud.example.test")) == 1


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        pytest.param(_status(302), "unexpected status 302", id="redirect"),
        pytest.param(_status(500), "unexpected status 500", id="server-error"),
        pytest.param(_refused, REFUSED, id="no-connection"),
        pytest.param(_garbled, GARBLED, id="not-http"),
        pytest.param(_after(60.1, _json(CONFIG)), TIMED_OUT, id="silent-too-long"),
    ],
)
def test_the_settings_that_cannot_be_read_fail_with_the_reason_and_the_address(
    answer: Answer, reason: str
) -> None:
    """The same holds for the settings, which are asked for once."""
    world = World(config=answer)

    with pytest.raises(RequestFailedError) as error:
        _ask(world, lambda worker: worker.analysis_config())

    assert str(error.value) == f"GET {CONFIG_URL}: {reason}"
    assert len(world.to("wordcloud.example.test")) == 1


def test_an_answer_within_60_seconds_is_waited_for() -> None:
    """The limit is 60 seconds for the whole of one request."""
    world = World(
        config=_after(59.9, _json(CONFIG)), results=_after(59.9, _status(204))
    )

    async def both(worker: WorkerClient) -> None:
        await worker.analysis_config()
        await worker.register(BODY)

    _ask(world, both)

    asked = [str(request.url) for request in world.to("wordcloud.example.test")]
    assert asked == [CONFIG_URL, RESULTS_URL]


def test_a_trickling_body_counts_for_the_limit_too() -> None:
    """Only the headers arriving in time is not enough."""

    async def slow_body(_request: httpx.Request) -> httpx.Response:
        class Slow(httpx.AsyncByteStream):
            async def __aiter__(self) -> AsyncIterator[bytes]:
                for _ in range(61):
                    await asyncio.sleep(1)
                    yield b" "

        return httpx.Response(200, stream=Slow())

    with pytest.raises(RequestFailedError, match=r"TimeoutError$"):
        _ask(World(config=slow_body), lambda worker: worker.analysis_config())


# --- the issuer


@pytest.mark.parametrize(
    ("answer", "reason"),
    [
        pytest.param(_status(500), "unexpected status 500", id="server-error"),
        pytest.param(_status(302), "unexpected status 302", id="redirect"),
        pytest.param(_refused, REFUSED, id="no-connection"),
        pytest.param(_garbled, GARBLED, id="not-http"),
        pytest.param(_after(60.1, _json({"value": "x"})), TIMED_OUT, id="silent"),
        pytest.param(_json({"count": 1}), NO_IDENTITY, id="no-value"),
        pytest.param(_json({"value": 7}), NO_IDENTITY, id="value-of-a-number"),
        pytest.param(_json(["x"]), NO_IDENTITY, id="an-array"),
        pytest.param(_status(200), NO_IDENTITY, id="not-json"),
    ],
)
def test_an_identity_that_cannot_be_had_fails_without_naming_the_job(
    answer: Answer, reason: str
) -> None:
    """Only the host is written down: the path and the query name the job."""
    world = World(issuer=answer)

    with pytest.raises(RequestFailedError) as error:
        _ask(world, lambda worker: worker.analysis_config())

    assert str(error.value) == f"GET {ISSUER_HOST}: {reason}"
    assert world.to("wordcloud.example.test") == []
    assert len(world.requests) == 1


@pytest.mark.parametrize(
    "missing", ["ACTIONS_ID_TOKEN_REQUEST_URL", "ACTIONS_ID_TOKEN_REQUEST_TOKEN"]
)
def test_a_job_without_the_permission_to_ask_for_an_identity_fails(
    missing: str,
) -> None:
    """The variables only exist where the job may have an identity."""
    environ = {name: value for name, value in ENVIRON.items() if name != missing}
    world = World()

    with pytest.raises(RequestFailedError) as error:
        _ask(world, lambda worker: worker.analysis_config(), environ=environ)

    assert str(error.value) == (
        f"{missing} is not set: the job needs the permission id-token: write"
    )
    assert world.requests == []
