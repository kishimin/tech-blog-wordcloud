"""Get an identity of the job for the Worker (docs/design.md 4.6)."""

import json
from collections.abc import Mapping

import httpx

from tech_blog_wordcloud.bounded_request import RequestFailedError, send

AUDIENCE = "tech-blog-wordcloud"
_URL = "ACTIONS_ID_TOKEN_REQUEST_URL"
_PERMISSION = "ACTIONS_ID_TOKEN_REQUEST_TOKEN"
_OK = 200


async def fetch_identity(client: httpx.AsyncClient, environ: Mapping[str, str]) -> str:
    """Ask the issuer for a new identity, which the Worker accepts for one request.

    A failure names the host of the issuer only: the rest of its address belongs to
    the job and is not written down.
    """
    url = _variable(environ, _URL)
    permission = _variable(environ, _PERMISSION)
    issuer = httpx.URL(url)
    # The address already has a query of its own, which a `params` would replace.
    asked = str(issuer.copy_merge_params({"audience": AUDIENCE}))
    target = str(issuer.copy_with(path="", query=None, fragment=None))
    response = await send(
        client,
        "GET",
        asked,
        target=target,
        accepted=(_OK,),
        headers={"Authorization": f"Bearer {permission}"},
    )
    identity = _identity_of(response.content)
    if identity is None:
        message = f"GET {target}: the answer holds no identity"
        raise RequestFailedError(message)
    return identity


def _variable(environ: Mapping[str, str], name: str) -> str:
    value = environ.get(name)
    if not value:
        message = f"{name} is not set: the job needs the permission id-token: write"
        raise RequestFailedError(message)
    return value


def _identity_of(content: bytes) -> str | None:
    try:
        payload: object = json.loads(content)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    value: object = payload.get("value")
    return value if isinstance(value, str) and value else None
