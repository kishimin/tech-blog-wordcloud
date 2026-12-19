"""Ask a medium for JSON."""

import json
from urllib.parse import quote

import httpx

from tech_blog_wordcloud.media_json import MediaFailedError

USER_AGENT = "tech-blog-wordcloud (+https://github.com/kishimin/tech-blog-wordcloud)"
_OK = 200


def path_segment(value: str) -> str:
    """Escape the value so that it is exactly one segment of a URL path."""
    escaped = quote(value, safe="")
    # Quoting leaves dots alone, and a segment of nothing but dots would be resolved
    # away as a reference to the directory.
    return escaped.replace(".", "%2E") if set(escaped) == {"."} else escaped


async def get_json(
    client: httpx.AsyncClient, url: str, params: dict[str, str] | None = None
) -> object:
    """Return the JSON of a successful answer, or raise MediaFailedError."""
    try:
        response = await client.get(url, params=params)
    except httpx.RequestError as error:
        message = f"the request failed: {error!r}"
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
