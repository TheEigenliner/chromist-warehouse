"""The hello service of path 2 (a Python Worker). Spike of M0-3 and M0-4.

Throwaway code. It answers `GET /hello` with the hello contract of the M0-3
spec. It loads FastAPI and the Anthropic SDK.

It answers `GET /stream/timed` and `GET /stream/claude` with the stream
contract of the M0-4 spec. The timed stream makes no request to another
host. The Claude stream makes one fixed request to the Claude API with the
Anthropic SDK. `claude_stream.py` holds that request and the reading of the
key. This file hands the environment bindings to it and reads none of them.

The Worker writes no log line of its own.

Cloudflare runs the top level of this module once, at deploy time, and keeps
a snapshot of the memory. Each isolate starts from that snapshot. So the
imports below are in the snapshot, and no value of one instance can be made
here: the runtime gives no clock and no randomness at the top level.
"""

import importlib
import json
import platform
import time
import uuid

from workers import asgi

from claude_stream import CallFailed, NoKey, open_claude_stream
from stream_events import timed_stream

# The libraries that Telmi's service will need on this path. The spike loads
# them both. It uses FastAPI for its routes and the Anthropic SDK for the
# Claude stream. This path has no Postgres driver (M0-5 decides on the
# database).
PLANNED_LIBRARIES = ("fastapi", "anthropic")


def _try_import(name: str) -> str:
    """Import one library. Give `ok`, or the name of the error."""
    try:
        importlib.import_module(name)
    except Exception as error:
        return type(error).__name__
    return "ok"


IMPORTS = {name: _try_import(name) for name in PLANNED_LIBRARIES}


class _Instance:
    """The start values of one isolate."""

    def __init__(self) -> None:
        self.instance_id = uuid.uuid4().hex
        self.started_at = time.monotonic()
        self.request_count = 0


# Made at the first request of an isolate, and not at import time.
_instance: _Instance | None = None


def _hello_body() -> dict:
    global _instance
    if _instance is None:
        _instance = _Instance()
    # One isolate runs one event loop, so a plain counter is safe.
    _instance.request_count += 1
    return {
        "path": "python-worker",
        "instance_id": _instance.instance_id,
        "request_count": _instance.request_count,
        "uptime_s": round(time.monotonic() - _instance.started_at, 3),
        # A Python Worker cannot read its resident memory.
        "rss_bytes": None,
        "imports": IMPORTS,
        "python": platform.python_version(),
    }


# The headers of a stream answer. The Worker sets no other header against
# buffering or compression, so the run shows what the platform does.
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
            # The ASGI server of the Workers runtime puts the environment
            # bindings of the Worker in the scope. Nothing else of the
            # request goes to the call.
            events = await open_claude_stream(request.scope["env"])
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

# The ASGI server of the Workers runtime stands where Uvicorn stands on path 1.
Default = asgi.entrypoint(app)
