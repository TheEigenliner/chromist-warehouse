"""The hello service of path 2 (a Python Worker). M0-3 spike, throwaway code.

It answers `GET /hello` with the hello contract of the M0-3 spec. It loads
FastAPI and the Anthropic SDK. It never calls the Anthropic SDK, and it uses
FastAPI only to route `/hello`. It reads no key, no secret and no binding,
and it makes no request to another host.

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

# The libraries that Telmi's service will need on this path. The spike loads
# them and calls none of them. FastAPI is the one exception: it routes
# `/hello`. This path has no Postgres driver (M0-5 decides on the database).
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


def _fastapi_app():
    from fastapi import FastAPI

    # One endpoint only: the pages of the API documentation are off.
    fastapi_app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @fastapi_app.get("/hello")
    async def hello() -> dict:
        return _hello_body()

    return fastapi_app


async def _plain_app(scope, receive, send) -> None:
    """The same contract with no framework, for a failed import of FastAPI."""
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
