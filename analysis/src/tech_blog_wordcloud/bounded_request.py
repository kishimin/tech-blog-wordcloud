"""One request to the Worker or the token issuer (docs/design.md 4.6)."""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass

import httpx

# Seconds for one request, from sending it to the last byte of the answer.
REQUEST_LIMIT = 60


class RequestFailedError(Exception):
    """A request failed in a way that the design expects.

    The message is safe to write down: it holds the method, the target and the
    reason, and never what the other side answered.
    """


@dataclass(frozen=True)
class Endpoint:
    """What one request asks for, and what a failure may say about it."""

    method: str
    url: str
    # Named by a failure instead of the URL, which may hold a secret.
    target: str
    # The statuses that count as success. A redirect is not among them.
    accepted: tuple[int, ...]


async def send(
    client: httpx.AsyncClient,
    endpoint: Endpoint,
    *,
    headers: Mapping[str, str],
    json: object = None,
) -> httpx.Response:
    """Send the request once and return the answer, or raise RequestFailedError.

    A redirect is not followed, so it is a status that is not accepted.
    """
    try:
        # The client has no timeouts of its own: each of them would apply to one wait
        # and not to the whole answer, the body included.
        async with asyncio.timeout(REQUEST_LIMIT):
            response = await client.request(
                endpoint.method, endpoint.url, headers=headers, json=json
            )
    except (httpx.RequestError, TimeoutError) as error:
        # Only the type: httpx quotes a malformed answer or header in its message.
        reason = type(error).__name__
        message = f"{endpoint.method} {endpoint.target}: the request failed: {reason}"
        raise RequestFailedError(message) from error
    if response.status_code not in endpoint.accepted:
        message = (
            f"{endpoint.method} {endpoint.target}: "
            f"unexpected status {response.status_code}"
        )
        raise RequestFailedError(message)
    return response
