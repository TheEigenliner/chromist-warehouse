"""Recorded lines of the stream measurement, written by hand.

They have the form of the results file. The checks of the stream summary
feed on them. No request made them.
"""

CLAUDE_END = {
    "stop_reason": "end_turn",
    "deltas": 20,
    "input_tokens": 24,
    "output_tokens": 187,
    "model": "claude-haiku-5-5",
    "client": "sdk",
}


def _line(**fields) -> dict:
    base = {
        "time": "2026-12-08T01:00:00.000Z",
        "step": "timed",
        "path": "path-1",
        "request": 1,
        "status": 200,
        "kind": "stream",
        "cf_error": None,
        "content_type": "text/event-stream",
        "content_encoding": None,
        "x_upstream_ms": None,
        "first_response_ms": 80.0,
        "first_event_ms": 81.0,
        "request_ms": 5000.0,
        "events": [],
        "end": None,
        "end_ms": None,
        "error_type": None,
        "api_status": None,
        "first_text_ms": None,
        "text_chars": None,
    }
    return {**base, **fields}


def _events(name: str, arrivals_ms: list[float], unit_gap_ms: int) -> list[dict]:
    return [
        {"name": name, "i": i, "unit_ms": (i - 1) * unit_gap_ms, "client_ms": at}
        for i, at in enumerate(arrivals_ms, start=1)
    ]


def _arrivals(gaps_ms: list[float]) -> list[float]:
    arrivals = [0.0]
    for gap in gaps_ms:
        arrivals.append(round(arrivals[-1] + gap, 1))
    return arrivals


def timed_line(gaps_ms: list[float] | None = None, **fields) -> dict:
    """One timed stream of path 1. The default has a tick every 250 ms."""
    arrivals = _arrivals([250.0] * 19 if gaps_ms is None else gaps_ms)
    events = _events("tick", arrivals, 250)
    events.append(
        {"name": "end", "i": None, "unit_ms": None, "client_ms": arrivals[-1]}
    )
    base = {"events": events, "end": {"ticks": 20}, "end_ms": 81.0 + arrivals[-1]}
    return _line(**{**base, **fields})


# A timed stream that a hop held back: every tick arrives with the last one.
HELD_BACK = [0.0] * 19


def claude_line(
    client_gap_ms: float = 40.0, unit_gap_ms: int = 40, deltas: int = 20, **fields
) -> dict:
    """One call to the Claude stream of path 1.

    The default has 20 deltas with 40 ms between them, at the unit and at
    the client: the spread is 760 ms at both.
    """
    arrivals = _arrivals([client_gap_ms] * (deltas - 1))
    events = _events("delta", arrivals, unit_gap_ms)
    events.append(
        {"name": "end", "i": None, "unit_ms": None, "client_ms": arrivals[-1]}
    )
    base = {
        "step": "claude",
        "events": events,
        "end": {**CLAUDE_END, "deltas": deltas},
        "end_ms": 600.0 + arrivals[-1],
        "first_text_ms": 600.0,
        "text_chars": 14 * deltas,
        "request_ms": 601.0 + arrivals[-1],
    }
    return _line(**{**base, **fields})


def cut_short(line: dict, events: int = 7) -> dict:
    """The same answer, cut after some of its events, with no `end` event."""
    cut = {"kind": "cut-short", "events": line["events"][:events]}
    return {**line, **cut, "end": None, "end_ms": None}


def no_stream(**fields) -> dict:
    """An answer that is no stream: an error status with no event."""
    base = {
        "status": 502,
        "kind": "error-status",
        "content_type": "application/json",
        "first_event_ms": None,
    }
    return _line(**{**base, **fields})


def error_1102(**fields) -> dict:
    base = {"status": 503, "kind": "error-1102", "cf_error": 1102}
    return no_stream(**base, content_type="text/plain", **fields)


def wake_line(**fields) -> dict:
    base = {
        "time": "2026-12-08T00:59:00.000Z",
        "step": "wake",
        "path": "path-1",
        "request": 1,
        "status": 200,
        "kind": "hello",
        "hello": True,
        "cf_error": None,
        "content_type": "application/json",
        "content_encoding": None,
        "x_upstream_ms": 47_900,
        "first_response_ms": 48_000.0,
        "request_ms": 48_001.0,
        "request_count": 1,
        "uptime_s": 3.1,
    }
    return {**base, **fields}


def numbered(lines: list[dict], **fields) -> list[dict]:
    """Give the lines as the requests 1, 2, 3 of one step, changed by `fields`."""
    return [
        {**line, "request": number, **fields}
        for number, line in enumerate(lines, start=1)
    ]
