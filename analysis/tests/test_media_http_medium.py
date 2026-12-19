"""Ask a medium for JSON: what is an answer, and what is a failure."""

import asyncio

import httpx
import pytest

from tech_blog_wordcloud.media_http import USER_AGENT, PacedClient, path_segment
from tech_blog_wordcloud.media_json import MediaFailedError
from tests.fake_media import (
    FakeMedia,
    Reply,
    broken_body_reply,
    bytes_reply,
    connection_refused,
    failing_reply,
    json_reply,
    slow_reply,
)
from tests.fast_forward_clock import START, run_fast_forward

URL = "https://qiita.com/api/v2/example"


def _get(media: FakeMedia, params: dict[str, str] | None = None) -> object:
    async def run() -> object:
        async with httpx.AsyncClient(
            transport=media, timeout=httpx.Timeout(None)
        ) as client:
            return await PacedClient(client).get_json(URL, params)

    return run_fast_forward(run())


# --- the user agent


def test_the_user_agent_names_the_project_and_its_repository() -> None:
    """The text is fixed, so that the media always see the same address."""
    assert (
        USER_AGENT
        == "tech-blog-wordcloud (+https://github.com/kishimin/tech-blog-wordcloud)"
    )


# --- the answer


def test_the_json_of_an_answer_is_returned_with_the_query_that_was_sent() -> None:
    """The parameters reach the medium, and the payload comes back parsed."""
    media = FakeMedia()
    media.serve(URL, {"a": [1, None, "x"]}, page="2", per_page="100")

    assert _get(media, {"page": "2", "per_page": "100"}) == {"a": [1, None, "x"]}


def test_a_request_without_parameters_has_no_query() -> None:
    """No parameters means no query at all."""
    media = FakeMedia()
    media.serve(URL, [])

    assert _get(media) == []
    assert media.seen[0].query == {}


def test_a_status_other_than_200_fails_with_the_status() -> None:
    """The message tells which status came back."""
    media = FakeMedia()
    media.answer(URL, json_reply([], 503))

    with pytest.raises(MediaFailedError, match=r"^unexpected status 503$"):
        _get(media)


def test_a_body_that_is_not_json_fails() -> None:
    """The message tells that the answer was not JSON."""
    media = FakeMedia()
    media.answer(URL, bytes_reply(b"<html>"))

    with pytest.raises(MediaFailedError, match=r"^the answer is not JSON$"):
        _get(media)


def test_a_connection_that_cannot_be_made_fails() -> None:
    """The message tells that the request failed, and says why."""
    media = FakeMedia()
    media.answer(URL, connection_refused())

    with pytest.raises(
        MediaFailedError,
        match=r"^the request failed: ConnectError\('connection refused'\)$",
    ):
        _get(media)


@pytest.mark.parametrize(
    ("reply", "kind"),
    [
        pytest.param(
            failing_reply(httpx.ReadError("connection reset")),
            "ReadError",
            id="read-error",
        ),
        pytest.param(
            failing_reply(httpx.RemoteProtocolError("server disconnected")),
            "RemoteProtocolError",
            id="remote-protocol-error",
        ),
        pytest.param(
            failing_reply(httpx.DecodingError("bad gzip")),
            "DecodingError",
            id="decoding-error",
        ),
        pytest.param(
            broken_body_reply(httpx.ReadError("connection reset")),
            "ReadError",
            id="read-error-in-the-body",
        ),
        pytest.param(
            broken_body_reply(httpx.RemoteProtocolError("incomplete body")),
            "RemoteProtocolError",
            id="remote-protocol-error-in-the-body",
        ),
    ],
)
def test_any_error_of_the_transport_fails_the_request_not_only_a_refusal(
    reply: Reply, kind: str
) -> None:
    """The design counts every httpx error of the network, in the body as well."""
    media = FakeMedia()
    media.answer(URL, reply)

    with pytest.raises(MediaFailedError, match=rf"^the request failed: {kind}\("):
        _get(media)


def test_an_answer_that_takes_too_long_fails() -> None:
    """The message tells that the request failed."""
    media = FakeMedia()
    media.answer(URL, slow_reply([], silent=31))

    with pytest.raises(
        MediaFailedError, match=r"^the request failed: TimeoutError\(\)$"
    ):
        _get(media)


def test_the_requests_of_one_client_are_a_second_apart() -> None:
    """The second request waits, and the first does not."""
    media = FakeMedia()
    media.serve(URL, [])

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=media, timeout=httpx.Timeout(None)
        ) as client:
            paced = PacedClient(client)
            await paced.get_json(URL)
            await paced.get_json(URL)
            await asyncio.sleep(5)
            await paced.get_json(URL)

    run_fast_forward(run())

    assert [seen.started_at - START for seen in media.seen] == pytest.approx(
        [0, 1, 6], abs=1e-6
    )


# --- the segment of a path


@pytest.mark.parametrize(
    ("value", "segment"),
    [
        ("kitchen-notes", "kitchen-notes"),
        ("A_b.c~d-9", "A_b.c~d-9"),
        ("a b", "a%20b"),
        ("a/b", "a%2Fb"),
        ("a?b#c", "a%3Fb%23c"),
        ("a%b", "a%25b"),
        ("日本", "%E6%97%A5%E6%9C%AC"),
        (".", "%2E"),
        ("..", "%2E%2E"),
        ("...", "%2E%2E%2E"),
        ("a..", "a.."),
        ("", ""),
    ],
)
def test_a_value_becomes_exactly_one_segment_of_a_path(
    value: str, segment: str
) -> None:
    """Nothing in the value can leave the segment, not even dots."""
    assert path_segment(value) == segment
