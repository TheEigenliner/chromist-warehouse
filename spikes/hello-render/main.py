"""The hello service of path 1 (Render). Spike of M0-3 and M0-4, throwaway code.

It answers `GET /hello` with the hello contract of the M0-3 spec. It loads
the planned libraries when it starts, and it never calls psycopg.

It answers `GET /stream/timed` and `GET /stream/claude` with the stream
contract of the M0-4 spec. The timed stream makes no request to another
host. The Claude stream makes one fixed request to the Claude API with the
Anthropic SDK. `claude_stream.py` holds that request and the reading of the
key, and no other file of the service reads a key.

The service writes no log line of its own.
"""

import importlib
import itertools
import json
import os
import platform
import time
import uuid

# This import comes before the first import of the Anthropic SDK: it takes
# every setting of the SDK but the two of the service out of the environment.
from claude_stream import CallFailed, NoKey, open_claude_stream
from rss import read_rss_bytes
from stream_events import timed_stream

STARTED_AT = time.monotonic()
INSTANCE_ID = uuid.uuid4().hex
# One process and one event loop, so a plain counter is safe.
REQUEST_COUNTER = itertools.count(1)

# The libraries that Telmi's service will need. The spike loads them all.
# It uses FastAPI for its routes and the Anthropic SDK for the Claude
# stream, and it never calls psycopg.
PLANNED_LIBRARIES = ("fastapi", "anthropic", "psycopg")


def _try_import(name: str) -> str:
    """Import one library. Give `ok`, or the name of the error."""
    try:
        importlib.import_module(name)
    except Exception as error:
        return type(error).__name__
    return "ok"


IMPORTS = {name: _try_import(name) for name in PLANNED_LIBRARIES}


def _hello_body() -> dict:
    return {
        "path": "render",
        "instance_id": INSTANCE_ID,
        "request_count": next(REQUEST_COUNTER),
        "uptime_s": round(time.monotonic() - STARTED_AT, 3),
        "rss_bytes": read_rss_bytes(),
        "imports": IMPORTS,
        "python": platform.python_version(),
    }


# The headers of a stream answer. The service sets no other header against
# buffering or compression, so the run shows what the platforms do.
STREAM_MEDIA_TYPE = "text/event-stream"
STREAM_HEADERS = {"Cache-Control": "no-store"}


def _fastapi_app():
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse, StreamingResponse

    # The pages of the API documentation are off.
    fastapi_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @fastapi_app.get("/hello")
    async def hello() -> dict:
        return _hello_body()

    def not_found() -> JSONResponse:
        return JSONResponse({"detail": "Not Found"}, status_code=404)

    # The two stream routes read no query string, no body and no header of
    # the request. A query string that is not empty gets HTTP 404.

    @fastapi_app.get("/stream/timed")
    async def stream_timed(request: Request):
        if request.url.query:
            return not_found()
        return StreamingResponse(
            timed_stream(), media_type=STREAM_MEDIA_TYPE, headers=STREAM_HEADERS
        )

    @fastapi_app.get("/stream/claude")
    async def stream_claude(request: Request):
        if request.url.query:
            return not_found()
        try:
            events = await open_claude_stream()
        except NoKey:
            return JSONResponse({"error": "no-key"}, status_code=503)
        except CallFailed as failure:
            body = {
                "error": "api-error",
                "type": failure.error_type,
                "status": failure.status,
            }
            return JSONResponse(body, status_code=502)
        return StreamingResponse(
            events, media_type=STREAM_MEDIA_TYPE, headers=STREAM_HEADERS
        )

    return fastapi_app


async def _plain_app(scope, receive, send) -> None:
    """The hello contract with no framework, for a failed import of FastAPI.

    It has no stream route: `/stream/timed` and `/stream/claude` get HTTP 404.
    """
    if scope["type"] != "http":
        return
    found = scope["method"] == "GET" and scope["path"] == "/hello"
    body = json.dumps(_hello_body() if found else {"detail": "Not Found"}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 200 if found else 404,
            "headers": [(b"content-type", b"application/json")],
        }
    )
    await send({"type": "http.response.body", "body": body})


app = _fastapi_app() if IMPORTS["fastapi"] == "ok" else _plain_app


if __name__ == "__main__":
    import uvicorn

    # One server process, with no worker pool: `rss_bytes` is then the
    # memory of the whole service. `workers=1` stops Uvicorn from reading a
    # worker count in `WEB_CONCURRENCY`. The host gives the port in `PORT`.
    # Render needs the address 0.0.0.0, and the laptop checks use loopback.
    uvicorn.run(
        app,
        host=os.environ.get("HELLO_BIND_HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "10000")),
        workers=1,
    )
