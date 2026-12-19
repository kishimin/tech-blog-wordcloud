"""Ask a medium for JSON."""

import asyncio
import json
from urllib.parse import quote

import httpx

from tech_blog_wordcloud.media_json import MediaFailedError

USER_AGENT = "tech-blog-wordcloud (+https://github.com/kishimin/tech-blog-wordcloud)"
_OK = 200
# Seconds for one request, and between the starts of two requests to one medium.
_LIMIT = 30
_INTERVAL = 1


def path_segment(value: str) -> str:
    """Escape the value so that it is exactly one segment of a URL path."""
    escaped = quote(value, safe="")
    # Quoting leaves dots alone, and a segment of nothing but dots would be resolved
    # away as a reference to the directory.
    return escaped.replace(".", "%2E") if set(escaped) == {"."} else escaped


class PacedClient:
    """Asks one medium for JSON, politely and for a limited time."""

    def __init__(self, client: httpx.AsyncClient) -> None:
        """Wrap a client that is used for this medium only."""
        self._client = client
        self._next_start: float | None = None
        self.last_url: str | None = None

    async def get_json(self, url: str, params: dict[str, str] | None = None) -> object:
        """Return the JSON of a successful answer, or raise MediaFailedError."""
        await self._wait_for_the_interval()
        # Whatever fails after this point, including the shape of the answer that
        # the caller reads, concerns this address.
        self.last_url = str(httpx.URL(url).copy_merge_params(params or {}))
        try:
            # The time of the whole answer, its body included, is limited here and
            # not by the client, whose limits apply to each wait on its own.
            async with asyncio.timeout(_LIMIT):
                response = await self._client.get(url, params=params)
        except (httpx.RequestError, TimeoutError) as error:
            # Only the type: httpx quotes a malformed answer in its message.
            message = f"the request failed: {type(error).__name__}"
            raise MediaFailedError(message) from error
        if response.status_code != _OK:
            message = f"unexpected status {response.status_code}"
            raise MediaFailedError(message)
        try:
            payload: object = json.loads(response.content)
        except ValueError as error:
            message = "the answer is not JSON"
            raise MediaFailedError(message) from error
        return payload

    async def _wait_for_the_interval(self) -> None:
        """Wait until a second has passed since the start of the last request."""
        loop = asyncio.get_running_loop()
        if self._next_start is not None:
            await asyncio.sleep(self._next_start - loop.time())
        self._next_start = loop.time() + _INTERVAL
