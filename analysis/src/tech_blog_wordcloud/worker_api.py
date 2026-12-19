"""Ask the Worker for the settings and send it the results (docs/design.md 4.6)."""

import json
from collections.abc import Mapping

import httpx

from tech_blog_wordcloud.analysis_config import (
    AnalysisConfig,
    ConfigShapeError,
    parse_config,
)
from tech_blog_wordcloud.bounded_request import Endpoint, RequestFailedError, send
from tech_blog_wordcloud.identity import fetch_identity

_OK = 200
_NO_CONTENT = 204


class WorkerClient:
    """The internal API of the Worker, one new identity for each request."""

    def __init__(
        self, client: httpx.AsyncClient, worker_url: str, environ: Mapping[str, str]
    ) -> None:
        """Use the client for the Worker and for the issuer named in the environment."""
        self._client = client
        self._origin = worker_url.rstrip("/")
        self._environ = environ

    async def analysis_config(self) -> AnalysisConfig:
        """Return the settings, or raise RequestFailedError."""
        url = f"{self._origin}/api/internal/analysis-config"
        response = await self._send(Endpoint("GET", url, url, accepted=(_OK,)))
        try:
            return parse_config(json.loads(response.content))
        except ValueError as error:
            message = f"GET {url}: the answer is not JSON"
            raise RequestFailedError(message) from error
        except ConfigShapeError as error:
            message = f"GET {url}: {error}"
            raise RequestFailedError(message) from error

    async def register(self, body: Mapping[str, object]) -> None:
        """Send the results, or raise RequestFailedError."""
        url = f"{self._origin}/api/internal/results"
        endpoint = Endpoint("PUT", url, url, accepted=(_OK, _NO_CONTENT))
        await self._send(endpoint, json=body)

    async def _send(self, endpoint: Endpoint, *, json: object = None) -> httpx.Response:
        # The identity expires within minutes, and the analysis takes longer than
        # that, so each request has one of its own.
        identity = await fetch_identity(self._client, self._environ)
        return await send(
            self._client,
            endpoint,
            headers={"Authorization": f"Bearer {identity}"},
            json=json,
        )
