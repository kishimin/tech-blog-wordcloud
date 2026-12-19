"""One request to the Worker or the token issuer (docs/design.md 4.6)."""

import asyncio
from collections.abc import Collection, Mapping

import httpx

# Seconds for one request, from sending it to the last byte of the answer.
REQUEST_LIMIT = 60


class RequestFailedError(Exception):
    """A request failed in a way that the design expects.

    The message is safe to write down: it holds the method, the target and the
    reason, and never what the other side answered.
    """


async def send(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    target: str,
    accepted: Collection[int],
    headers: Mapping[str, str],
    json: object = None,
) -> httpx.Response:
    """Send the request once and return the answer, or raise RequestFailedError.

    A redirect is not followed and so counts as a status that is not accepted. The
    `target` is what the failure names instead of the URL, which may hold a secret.
    """
    try:
        # The client has no timeouts of its own: each of them would apply to one wait
        # and not to the whole answer, the body included.
        async with asyncio.timeout(REQUEST_LIMIT):
            response = await client.request(method, url, headers=headers, json=json)
    except (httpx.RequestError, TimeoutError) as error:
        message = f"{method} {target}: the request failed: {error!r}"
        raise RequestFailedError(message) from error
    if response.status_code not in accepted:
        message = f"{method} {target}: unexpected status {response.status_code}"
        raise RequestFailedError(message)
    return response
