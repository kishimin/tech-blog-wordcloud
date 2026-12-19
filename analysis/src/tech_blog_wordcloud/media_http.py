"""Ask a medium for JSON."""

import json
from urllib.parse import quote

import httpx

from tech_blog_wordcloud.media_json import MediaFailure

USER_AGENT = "tech-blog-wordcloud (+https://github.com/kishimin/tech-blog-wordcloud)"
_OK = 200


def path_segment(value: str) -> str:
    """Escape the value so that it is exactly one segment of a URL path."""
    # Dots are left alone by quoting, and a segment of dots would be resolved away.
    return (
        quote(value, safe="").replace(".", "%2E")
        if set(value) == {"."}
        else quote(value, safe="")
    )


async def get_json(
    client: httpx.AsyncClient, url: str, params: dict[str, str] | None = None
) -> object:
    """Return the JSON of a successful answer, or raise MediaFailure."""
    try:
        response = await client.get(url, params=params)
    except httpx.RequestError as error:
        message = f"the request failed: {error!r}"
        raise MediaFailure(message) from error
    if response.status_code != _OK:
        message = f"unexpected status {response.status_code}"
        raise MediaFailure(message)
    try:
        payload: object = json.loads(response.content)
    except ValueError as error:
        message = "the answer is not JSON"
        raise MediaFailure(message) from error
    return payload
