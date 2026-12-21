"""Send what a program asks of any other host to a server on this machine."""

# The analysis is run as the command docs/design.md 4.6 defines, in a process of its
# own, so its transport cannot be replaced with an argument. httpx's own transports
# are changed instead, when that process starts: nothing about the program is.
#
# A request to another host is sent to the server directly, past the proxies of the
# sandbox, which are closed. Everything else keeps going through them, so a client
# other than httpx still cannot leave the machine.

# pyright: strict

from __future__ import annotations

import os

import httpx

# The origin of that server, for the process this is installed in.
ORIGIN = "ACCEPTANCE_ORIGIN"
# The path under which the server receives them: /elsewhere/<host>/<path>.
ELSEWHERE = "/elsewhere/"
LOOPBACK = "127.0.0.1"


def _redirected(origin: str, request: httpx.Request) -> httpx.Request:
    path = request.url.raw_path.decode("ascii")
    url = httpx.URL(f"{origin}{ELSEWHERE}{request.url.host}{path}")
    headers = [
        (name, value)
        for name, value in request.headers.multi_items()
        if name.lower() != "host"
    ]
    return httpx.Request(
        request.method,
        url,
        headers=[("host", url.netloc.decode("ascii")), *headers],
        stream=request.stream,
        extensions=request.extensions,
    )


def install() -> None:
    """Redirect every request of httpx in this process that would leave the machine."""
    origin = os.environ[ORIGIN]
    send_async = httpx.AsyncHTTPTransport.handle_async_request
    send = httpx.HTTPTransport.handle_request
    # Without a proxy, whatever the environment of the process says.
    direct_async = httpx.AsyncHTTPTransport()
    direct = httpx.HTTPTransport()

    async def send_async_here(
        self: httpx.AsyncHTTPTransport, request: httpx.Request
    ) -> httpx.Response:
        if request.url.host == LOOPBACK:
            return await send_async(self, request)
        return await send_async(direct_async, _redirected(origin, request))

    def send_here(self: httpx.HTTPTransport, request: httpx.Request) -> httpx.Response:
        if request.url.host == LOOPBACK:
            return send(self, request)
        return send(direct, _redirected(origin, request))

    httpx.AsyncHTTPTransport.handle_async_request = send_async_here
    httpx.HTTPTransport.handle_request = send_here
