"""The HTTP transport that the Anthropic SDK gets on this Worker. M0-4 spike.

On a Python Worker the SDK sends its request with `httpx2`, and `httpx2`
uses the `fetch` of the Workers runtime (the package `httpx2-jsfetch`).
Version 1.0 of that package gives each part of a response body as a
`memoryview`. The stream reader of the SDK needs `bytes`: with a
`memoryview` it stops with an `AttributeError` at the first event.

The transport below changes nothing of a request. It gives each part of a
response body as `bytes`, and it does nothing else.

The Worker imports this module at the first call of the Claude stream, and
not at the top level: a failed import of `httpx2` must not stop `/hello`.
"""

import httpx2


class _BytesStream(httpx2.AsyncByteStream):
    """A response body that gives each of its parts as `bytes`."""

    def __init__(self, parts: httpx2.AsyncByteStream) -> None:
        self._parts = parts

    async def __aiter__(self):
        async for part in self._parts:
            yield bytes(part)

    async def aclose(self) -> None:
        await self._parts.aclose()


class BytesTransport(httpx2.AsyncHTTPTransport):
    """The default transport of `httpx2`, with response bodies in `bytes`."""

    async def handle_async_request(self, request: httpx2.Request) -> httpx2.Response:
        response = await super().handle_async_request(request)
        response.stream = _BytesStream(response.stream)
        return response
