"""Recorded lines, written by hand in the form of the results file.

The checks of the summary feed on them. No request made them.
"""

ALL_OK = {"fastapi": "ok", "anthropic": "ok", "psycopg": "ok"}
MB = 1024 * 1024


def line(**fields) -> dict:
    """One recorded line: a warm hello answer of path 1, changed by `fields`."""
    base = {
        "time": "2026-12-05T01:00:00.000Z",
        "phase": "after-idle",
        "attempt": 1,
        "request": 1,
        "path": "path-1",
        "status": 200,
        "kind": "hello",
        "hello": True,
        "cf_error": None,
        "first_response_ms": 40.0,
        "request_ms": 41.0,
        "hello_ms": 41.0,
        "x_upstream_ms": 30,
        "instance_id": "a" * 32,
        "request_count": 1,
        "uptime_s": 0.5,
        "rss_bytes": 100 * MB,
        "imports": ALL_OK,
    }
    return {**base, **fields}


def not_hello(**fields) -> dict:
    """One recorded line of a response that is not a hello answer."""
    empty = {
        "status": 502,
        "kind": "error-status",
        "hello": False,
        "hello_ms": None,
        "x_upstream_ms": None,
        "instance_id": None,
        "request_count": None,
        "uptime_s": None,
        "rss_bytes": None,
        "imports": None,
    }
    return line(**{**empty, **fields})


# The four runs of the spec's table, in its order.
COLD_INSIDE_THE_LIMIT = [line(attempt=1, hello_ms=42_000.0, uptime_s=3.2)]
COLD_OVER_THE_LIMIT = [line(attempt=2, hello_ms=61_000.0, uptime_s=3.2)]
WARM = [line(attempt=3, hello_ms=180.0, request_count=7, uptime_s=900.0)]
FIRST_RESPONSE_NOT_HELLO = [
    not_hello(attempt=4, request=1),
    line(attempt=4, request=2, hello_ms=30_000.0, uptime_s=2.0),
]
FOUR_RUNS = (
    COLD_INSIDE_THE_LIMIT + COLD_OVER_THE_LIMIT + WARM + FIRST_RESPONSE_NOT_HELLO
)


PATH_2_OK = {"fastapi": "ok", "anthropic": "ok"}


def path_2_line(**fields) -> dict:
    base = {
        "path": "path-2",
        "x_upstream_ms": None,
        "rss_bytes": None,
        "imports": PATH_2_OK,
        "hello_ms": 300.0,
        "request_count": 4,
    }
    return line(**{**base, **fields})
