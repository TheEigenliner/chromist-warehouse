"""The hello service of path 1 (Render). M0-3 spike, throwaway code.

It answers `GET /hello` with the hello contract of the M0-3 spec. It loads
the planned libraries when it starts. It calls neither the Anthropic SDK
nor psycopg, and it uses FastAPI only to route `/hello`. It reads no key
and no secret, and it makes no request to another host.
"""

import importlib
import itertools
import json
import os
import platform
import time
import uuid

from rss import read_rss_bytes

STARTED_AT = time.monotonic()
INSTANCE_ID = uuid.uuid4().hex
# One process and one event loop, so a plain counter is safe.
REQUEST_COUNTER = itertools.count(1)

# The libraries that Telmi's service will need. The spike loads them and
# calls none of them. FastAPI is the one exception: it routes `/hello`.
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
