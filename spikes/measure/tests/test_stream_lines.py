"""Checks of what the stream measurement records for one request.

Each test puts a local stub where a deployed unit will stand. The tests
read the results file, which is what the script gives to the owner.
"""

import itertools
import json
import time
from datetime import datetime
from pathlib import Path

import pytest
from stream_stubs import (
    CLAUDE_END,
    MARKER,
    Asked,
    Stream,
    claude_stream,
    event,
    of_step,
    path_stub,
    quick,
    run,
    timed_stream,
    unit,
)
from stubs import Reply, closed_address, html_reply, json_reply

STREAM_FIELDS = {
    "time",
    "step",
    "path",
    "request",
    "status",
    "kind",
    "cf_error",
    "content_type",
    "content_encoding",
    "x_upstream_ms",
    "first_response_ms",
    "first_event_ms",
    "request_ms",
    "events",
    "end",
    "end_ms",
    "error_type",
    "api_status",
    "first_text_ms",
    "text_chars",
}


def _one(tmp_path: Path, answer: Reply | Stream, step: str = "timed", **fields) -> dict:
    """Send one request of a step to a path 2 that gives this answer."""
    counts = {
        "timed": {"timed_runs": 1},
        "timed-gzip": {"gzip_runs": 1},
        "claude": {"claude_calls": 1},
    }[step]
    with path_stub(lambda asked: answer) as path_2:
        lines = run(tmp_path, quick(path_2=path_2.address, **counts, **fields))
    (line,) = lines
    return line


def test_a_timed_stream_gives_one_line_with_the_recorded_fields(
    tmp_path: Path,
) -> None:
    answer = timed_stream(gap_s=0.01)
    answer.headers["x-upstream-ms"] = "4810"
    before = time.time()

    line = _one(tmp_path, answer)

    assert set(line) == STREAM_FIELDS
    assert (line["step"], line["path"], line["request"]) == ("timed", "path-2", 1)
    asked_at = datetime.fromisoformat(line["time"]).timestamp()
    assert before - 1 <= asked_at <= time.time()
    assert (line["status"], line["kind"], line["cf_error"]) == (200, "stream", None)
    # The media type, with no parameter of the header.
    assert line["content_type"] == "text/event-stream"
    assert line["content_encoding"] is None
    assert line["x_upstream_ms"] == 4810
    assert line["end"] == {"ticks": 20}
    # A timed stream has no text and no error.
    assert line["first_text_ms"] is None and line["text_chars"] is None
    assert line["error_type"] is None and line["api_status"] is None
    assert (
        0
        < line["first_response_ms"]
        <= line["first_event_ms"]
        <= line["end_ms"]
        <= line["request_ms"]
    )


def test_each_event_is_recorded_with_its_name_its_numbers_and_its_time(
    tmp_path: Path,
) -> None:
    line = _one(tmp_path, timed_stream(gap_s=0.03))

    events = line["events"]
    assert [found["name"] for found in events] == ["tick"] * 20 + ["end"]
    assert all(set(found) == {"name", "i", "unit_ms", "client_ms"} for found in events)
    ticks = events[:20]
    assert [tick["i"] for tick in ticks] == list(range(1, 21))
    assert [tick["unit_ms"] for tick in ticks] == [250 * n for n in range(20)]
    assert (events[20]["i"], events[20]["unit_ms"]) == (None, None)
    # The time at the client counts from the first event, and it is the
    # time of the arrival: the stub sends one tick every 30 ms.
    assert ticks[0]["client_ms"] == 0
    gaps = [
        later["client_ms"] - earlier["client_ms"]
        for earlier, later in itertools.pairwise(ticks)
    ]
    assert sum(gap >= 15 for gap in gaps) >= 17
    assert 19 * 30 * 0.9 <= ticks[19]["client_ms"] <= 19 * 30 * 3


def test_a_claude_stream_adds_the_end_fields_the_two_times_and_the_text_length(
    tmp_path: Path,
) -> None:
    answer = claude_stream(gap_s=0.02, deltas=5, text="one\ntwo\n")

    line = _one(tmp_path, answer, step="claude")

    assert (line["step"], line["kind"]) == ("claude", "stream")
    assert line["end"] == {**CLAUDE_END, "deltas": 5}
    assert line["text_chars"] == 5 * len("one\ntwo\n")
    deltas = line["events"][:5]
    assert [found["name"] for found in line["events"]] == ["delta"] * 5 + ["end"]
    assert [found["unit_ms"] for found in deltas] == [0, 40, 80, 120, 160]
    assert line["first_text_ms"] == line["first_event_ms"]
    # Four gaps of 20 ms lie between the first text and the end.
    assert line["end_ms"] - line["first_text_ms"] >= 4 * 20 * 0.9
    assert line["end_ms"] <= line["request_ms"]


def test_the_first_text_is_the_first_delta_that_holds_text(tmp_path: Path) -> None:
    answer = Stream(
        [
            (0.0, event("delta", {"i": 1, "unit_ms": 0, "text": ""})),
            (0.1, event("delta", {"i": 2, "unit_ms": 100, "text": "one\n"})),
            (0.0, event("end", CLAUDE_END)),
        ]
    )

    line = _one(tmp_path, answer, step="claude")

    assert line["first_text_ms"] - line["first_event_ms"] >= 90
    assert line["text_chars"] == 4


def test_a_line_never_holds_the_text_an_address_or_another_header(
    tmp_path: Path,
) -> None:
    answer = claude_stream(text=f"a text of {MARKER}\n")
    answer.headers.update(
        {
            "request-id": f"req_{MARKER}",
            "anthropic-organization-id": MARKER,
            "cf-ray": f"{MARKER}-SYD",
            "set-cookie": f"visit={MARKER}",
            "x-upstream-ms": "12",
        }
    )
    # An event with more fields than the contract, and an event with a
    # name and a number that the contract does not have.
    answer.parts.insert(
        1, (0.0, event("delta", {"i": 2, "unit_ms": 5, "id": MARKER, "text": "x"}))
    )
    answer.parts.insert(2, (0.0, event(f"note {MARKER}", {"i": MARKER})))
    answer.parts[-1] = (
        0.0,
        event("end", {**CLAUDE_END, "request_id": MARKER, "model": f"a {MARKER}"}),
    )

    with path_stub(unit("render", claude=lambda: answer)) as path_1:
        results = tmp_path / "results.jsonl"
        lines = run(tmp_path, quick(path_1=path_1.address, claude_calls=1))
        text = results.read_text()
        port = str(path_1.port)

    assert MARKER not in text
    assert "127.0.0.1" not in text and "localhost" not in text and port not in text
    (line,) = of_step(lines, "claude")
    assert line["path"] == "path-1"
    assert set(line) == STREAM_FIELDS
    assert set(line["end"]) == set(CLAUDE_END)
    # A name that the script does not know is recorded as `other`.
    assert line["end"]["model"] == "other"
    assert line["events"][2] == {
        "name": "other",
        "i": None,
        "unit_ms": None,
        "client_ms": line["events"][2]["client_ms"],
    }


def test_the_plain_steps_ask_for_no_compression_and_the_gzip_step_asks_for_gzip(
    tmp_path: Path,
) -> None:
    with path_stub(unit("python-worker")) as path_2:
        run(
            tmp_path,
            quick(path_2=path_2.address, timed_runs=1, gzip_runs=1, claude_calls=1),
        )
        asked = path_2.requests

    assert [found.target for found in asked] == [
        "/stream/timed",
        "/stream/timed",
        "/stream/claude",
    ]
    encodings = [found.headers["accept-encoding"] for found in asked]
    assert encodings == ["identity", "gzip", "identity"]
    assert {found.headers["accept"] for found in asked} == {"text/event-stream"}
    # The script sends nothing else of its own, and no body.
    for found in asked:
        assert set(found.headers) == {"host", "accept", "accept-encoding"}


def test_a_gzip_stream_is_decoded_as_it_arrives(tmp_path: Path) -> None:
    answer = timed_stream(gap_s=0.03)
    answer.gzip = "flush"

    line = _one(tmp_path, answer, step="timed-gzip")

    assert (line["kind"], line["content_encoding"]) == ("stream", "gzip")
    ticks = line["events"][:20]
    assert [tick["i"] for tick in ticks] == list(range(1, 21))
    # Each tick has the time of its own arrival, and not the time of the end.
    gaps = [
        later["client_ms"] - earlier["client_ms"]
        for earlier, later in itertools.pairwise(ticks)
    ]
    assert sum(gap >= 15 for gap in gaps) >= 17
    assert ticks[19]["client_ms"] >= 19 * 30 * 0.9


def test_a_gzip_stream_that_a_hop_holds_back_shows_its_events_together(
    tmp_path: Path,
) -> None:
    answer = timed_stream(gap_s=0.03)
    answer.gzip = "hold"

    line = _one(tmp_path, answer, step="timed-gzip")

    assert (line["kind"], line["content_encoding"]) == ("stream", "gzip")
    ticks = line["events"][:20]
    assert len(ticks) == 20
    # The compressor gave the events at the end, so they arrive together.
    assert ticks[19]["client_ms"] < 100
    assert line["first_event_ms"] >= 19 * 30 * 0.9


def test_a_stream_that_ends_with_no_end_event_is_cut_short(tmp_path: Path) -> None:
    answer = claude_stream(deltas=4)
    del answer.parts[-1]

    line = _one(tmp_path, answer, step="claude")

    assert (line["status"], line["kind"]) == (200, "cut-short")
    assert [found["name"] for found in line["events"]] == ["delta"] * 4
    assert line["end"] is None and line["end_ms"] is None
    assert line["text_chars"] == 4 * len("one\ntwo\nthree\n")


def test_a_stream_whose_connection_breaks_is_cut_short(tmp_path: Path) -> None:
    answer = timed_stream(ticks=7, end=False)
    answer.complete = False

    line = _one(tmp_path, answer)

    assert (line["status"], line["kind"]) == (200, "cut-short")
    assert len(line["events"]) == 7


def test_a_stream_with_no_event_at_all_is_cut_short(tmp_path: Path) -> None:
    line = _one(tmp_path, Stream([]), step="claude")

    assert (line["status"], line["kind"]) == (200, "cut-short")
    assert line["events"] == []
    assert line["first_event_ms"] is None


def test_an_error_event_is_recorded_with_its_type_and_is_not_cut_short(
    tmp_path: Path,
) -> None:
    answer = claude_stream(deltas=3)
    answer.parts[-1] = (0.0, event("error", {"type": "overloaded_error"}))

    line = _one(tmp_path, answer, step="claude")

    assert (line["status"], line["kind"]) == (200, "error-event")
    assert line["error_type"] == "overloaded_error"
    assert line["end"] is None
    assert [found["name"] for found in line["events"]] == ["delta"] * 3 + ["error"]


def test_a_unit_with_no_key_is_recorded_as_no_key(tmp_path: Path) -> None:
    line = _one(tmp_path, json_reply({"error": "no-key"}, 503), step="claude")

    assert (line["status"], line["kind"]) == (503, "no-key")
    assert line["content_type"] == "application/json"
    assert line["events"] == [] and line["end"] is None


def test_an_api_error_is_recorded_with_its_type_and_its_status(
    tmp_path: Path,
) -> None:
    body = {"error": "api-error", "type": "invalid_request_error", "status": 400}

    line = _one(tmp_path, json_reply(body, 502), step="claude")

    assert (line["status"], line["kind"]) == (502, "api-error")
    assert (line["error_type"], line["api_status"]) == ("invalid_request_error", 400)


def test_an_api_that_gave_no_answer_has_no_status(tmp_path: Path) -> None:
    body = {"error": "api-error", "type": "APIConnectionError", "status": None}

    line = _one(tmp_path, json_reply(body, 502), step="claude")

    assert (line["kind"], line["error_type"], line["api_status"]) == (
        "api-error",
        "APIConnectionError",
        None,
    )


@pytest.mark.parametrize(
    "reply",
    [
        Reply(503, b"error code: 1102", {"content-type": "text/plain"}),
        html_reply("<html><title>Error 1102</title> Ray ID: 1 for 203.0.113.9", 503),
        json_reply({"cloudflare_error": True, "error_code": 1102}, 503),
    ],
)
def test_error_1102_is_read_as_in_m0_3(tmp_path: Path, reply: Reply) -> None:
    line = _one(tmp_path, reply, step="claude")

    assert (line["kind"], line["cf_error"]) == ("error-1102", 1102)
    # The page can show the address of the caller, so the script drops it.
    assert "203.0.113.9" not in json.dumps(line)


def test_other_answers_get_the_kinds_of_m0_3(tmp_path: Path) -> None:
    kinds = []
    for number, reply in enumerate(
        [
            Reply(530, b"error code: 1016", {"content-type": "text/plain"}),
            json_reply({"detail": "Not Found"}, 404),
            html_reply("<html>a loading page</html>"),
            json_reply({"some": "body"}),
        ]
    ):
        folder = tmp_path / str(number)
        folder.mkdir()
        line = _one(folder, reply)
        kinds.append((line["kind"], line["cf_error"]))

    assert kinds == [
        ("cloudflare-error", 1016),
        ("error-status", None),
        ("html-page", None),
        ("other-body", None),
    ]


def test_a_stream_that_does_not_end_is_a_timeout_and_the_run_goes_on(
    tmp_path: Path,
) -> None:
    slow = Stream(
        [(0.0, event("tick", {"i": 1, "unit_ms": 0})), (5.0, event("end", {}))]
    )
    answers = iter([slow, timed_stream()])

    with path_stub(lambda asked: next(answers)) as path_2:
        started = time.monotonic()
        lines = run(
            tmp_path, quick(path_2=path_2.address, timed_runs=2, stream_budget_s=0.3)
        )
        took = time.monotonic() - started

    assert [row["kind"] for row in lines] == ["timeout", "stream"]
    assert lines[0]["status"] == 200
    assert len(lines[0]["events"]) == 1
    assert 280 <= lines[0]["request_ms"] <= 1500
    assert took < 3


def test_a_path_that_refuses_the_connection_is_recorded_and_the_run_goes_on(
    tmp_path: Path,
) -> None:
    lines = run(tmp_path, quick(path_2=closed_address(), timed_runs=2))

    assert [row["kind"] for row in lines] == ["refused", "refused"]
    assert [row["request"] for row in lines] == [1, 2]
    assert lines[0]["status"] is None and lines[0]["events"] == []
    assert lines[0]["request_ms"] is not None


def test_each_request_asks_the_route_of_its_step(tmp_path: Path) -> None:
    def play(asked: Asked) -> Stream:
        return claude_stream() if asked.target == "/stream/claude" else timed_stream()

    with path_stub(play) as path_2:
        lines = run(
            tmp_path,
            quick(
                path_2=path_2.address + "/",
                timed_runs=1,
                claude_calls=1,
                series_calls=1,
            ),
        )
        targets = path_2.targets()

    assert targets == ["/stream/timed", "/stream/claude", "/stream/claude"]
    assert [row["step"] for row in lines] == ["timed", "claude", "series"]
    assert [row["events"][0]["name"] for row in lines] == ["tick", "delta", "delta"]


def test_an_answer_that_the_script_cannot_decode_is_named_so(tmp_path: Path) -> None:
    kinds = []
    for number, encoding in enumerate(["br", "gzip"]):
        answer = timed_stream()
        # The header names an encoding, and the body is plain text.
        answer.headers["content-encoding"] = encoding
        folder = tmp_path / str(number)
        folder.mkdir()
        line = _one(folder, answer)
        kinds.append((line["status"], line["kind"], line["content_encoding"]))
        assert line["events"] == []

    assert kinds == [(200, "other-encoding", "br"), (200, "other-encoding", "gzip")]


def test_a_body_with_no_end_stops_at_the_size_limit(tmp_path: Path) -> None:
    # A comment line of a megabyte and a half, and no event.
    endless = Stream([(0.0, b":" + b"x" * 1_500_000 + b"\n")])

    line = _one(tmp_path, endless)

    assert (line["status"], line["kind"]) == (200, "over-size")


# What a hostile or a broken server can put into a line.

AN_ADDRESS = "203.0.113.9"
A_HOST = "unit.example.com"
A_KEY_PART = "sk-ant-api03-" + "A" * 40


@pytest.mark.parametrize("value", [AN_ADDRESS, A_HOST, "localhost", A_KEY_PART])
def test_a_value_that_is_no_known_name_never_reaches_a_line(
    tmp_path: Path, value: str
) -> None:
    answer = claude_stream(deltas=2)
    answer.headers["content-type"] = f"{value}/{value}"
    answer.headers["content-encoding"] = value
    answer.parts.insert(1, (0.0, event(value, {"i": value, "unit_ms": value})))
    stream_end = {
        **CLAUDE_END,
        "stop_reason": value,
        "model": value,
        "client": value,
        "deltas": value,
    }
    answer.parts[-1] = (0.0, event("end", stream_end))
    error = claude_stream(deltas=1)
    error.parts[-1] = (0.0, event("error", {"type": value}))
    refused = json_reply({"error": "api-error", "type": value, "status": value}, 502)
    answers = iter([answer, error, refused])

    with path_stub(lambda asked: next(answers)) as path_2:
        results = tmp_path / "results.jsonl"
        lines = run(tmp_path, quick(path_2=path_2.address, claude_calls=3))
        text = results.read_text()

    assert value not in text
    assert [row["kind"] for row in lines] == [
        "other-encoding",
        "error-event",
        "api-error",
    ]
    assert (lines[0]["content_type"], lines[0]["content_encoding"]) == (
        "other",
        "other",
    )
    assert (lines[1]["error_type"], lines[2]["error_type"]) == ("other", "other")
    assert lines[2]["api_status"] is None


def test_the_names_of_the_end_event_are_checked_one_by_one(tmp_path: Path) -> None:
    answer = claude_stream(deltas=2)
    stream_end = {
        **CLAUDE_END,
        "stop_reason": "localhost",
        "model": A_KEY_PART,
        "client": A_HOST,
        "deltas": AN_ADDRESS,
        "input_tokens": True,
    }
    answer.parts[-1] = (0.0, event("end", stream_end))

    line = _one(tmp_path, answer, step="claude")

    assert line["kind"] == "stream"
    assert line["end"] == {
        "stop_reason": "other",
        "deltas": None,
        "input_tokens": None,
        "output_tokens": 187,
        "model": "other",
        "client": "other",
    }


@pytest.mark.parametrize(
    "error_type",
    [
        "overloaded_error",
        "invalid_request_error",
        "request_too_large",
        "APIConnectionError",
        "APITimeoutError",
        "InternalServerError",
    ],
)
def test_the_error_types_of_the_api_and_of_the_sdk_are_recorded(
    tmp_path: Path, error_type: str
) -> None:
    body = {"error": "api-error", "type": error_type, "status": 529}

    line = _one(tmp_path, json_reply(body, 502), step="claude")

    assert (line["error_type"], line["api_status"]) == (error_type, 529)


def test_the_model_and_the_stop_reasons_of_the_api_are_recorded(tmp_path: Path) -> None:
    answer = claude_stream(deltas=2)
    stream_end = {
        **CLAUDE_END,
        "stop_reason": "max_tokens",
        "model": "claude-haiku-5-5-20261001",
        "client": "fetch",
    }
    answer.parts[-1] = (0.0, event("end", stream_end))

    line = _one(tmp_path, answer, step="claude")

    assert line["end"]["stop_reason"] == "max_tokens"
    assert line["end"]["model"] == "claude-haiku-5-5-20261001"
    assert line["end"]["client"] == "fetch"


def test_a_response_that_the_script_cannot_read_does_not_end_the_run(
    tmp_path: Path,
) -> None:
    huge = "1" + "0" * 400
    deep = "[" * 100_000 + "]" * 100_000
    huge_number = Stream(
        [
            (0.0, f'event: tick\ndata: {{"i": {huge}, "unit_ms": 1e999}}\n\n'.encode()),
            (0.0, event("end", {"ticks": 20})),
        ]
    )
    deep_event = Stream(
        [
            (0.0, f"event: tick\ndata: {deep}\n\n".encode()),
            (0.0, event("end", {"ticks": 20})),
        ]
    )
    deep_body = Reply(502, deep.encode(), {"content-type": "application/json"})
    answers = iter([huge_number, deep_event, deep_body, timed_stream()])

    with path_stub(lambda asked: next(answers)) as path_2:
        lines = run(tmp_path, quick(path_2=path_2.address, timed_runs=4))

    # The run goes on after each of them, and the last request is whole.
    assert [row["kind"] for row in lines] == [
        "stream",
        "stream",
        "unreadable",
        "stream",
    ]
    assert lines[2]["status"] == 502
    assert lines[0]["events"][0]["i"] is None
    assert lines[0]["events"][0]["unit_ms"] is None
    assert lines[1]["events"][0]["i"] is None
