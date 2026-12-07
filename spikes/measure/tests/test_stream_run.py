"""Checks of one run of the stream measurement: its steps, its pace, its limit.

Each test puts a local stub where a deployed unit will stand. The tests
read the results file and what the stubs were asked.
"""

import itertools
import time
from pathlib import Path

import pytest
from stream_stubs import (
    MARKER,
    Asked,
    Stream,
    claude_stream,
    of_step,
    path_stub,
    quick,
    run,
    timed_stream,
    unit,
)
from stubs import FakeInstance, Reply, json_reply

import streams
from streams import (
    CLAUDE_CALL_LIMIT,
    STREAM_DEFAULTS,
    CallBudget,
    OverTheCallLimit,
    StreamSettings,
    measure_streams,
    planned_claude_calls,
)

WAKE_FIELDS = {
    "time",
    "step",
    "path",
    "request",
    "status",
    "kind",
    "hello",
    "cf_error",
    "content_type",
    "content_encoding",
    "x_upstream_ms",
    "first_response_ms",
    "request_ms",
    "request_count",
    "uptime_s",
}


def test_the_defaults_are_those_of_the_spec() -> None:
    # 10 timed streams and 10 with gzip asked, on each path.
    assert (STREAM_DEFAULTS.timed_runs, STREAM_DEFAULTS.gzip_runs) == (10, 10)
    # 20 calls on each path, one every 5 seconds.
    assert (STREAM_DEFAULTS.claude_calls, STREAM_DEFAULTS.claude_every_s) == (20, 5)
    # The series of 100 calls on path 2, one every 2 seconds.
    assert (STREAM_DEFAULTS.series_calls, STREAM_DEFAULTS.series_every_s) == (100, 2)
    # Up to 180 seconds for the hello answer of the wake.
    assert STREAM_DEFAULTS.wake_budget_s == 180


def test_one_run_has_the_steps_of_the_spec_in_its_order(tmp_path: Path) -> None:
    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                timed_runs=2,
                gzip_runs=2,
                claude_calls=3,
                series_calls=4,
            ),
        )
        asked_1, asked_2 = path_1.targets(), path_2.targets()

    assert [(row["step"], row["path"], row["request"]) for row in lines] == [
        ("wake", "path-1", 1),
        ("timed", "path-1", 1),
        ("timed", "path-1", 2),
        ("timed", "path-2", 1),
        ("timed", "path-2", 2),
        ("timed-gzip", "path-1", 1),
        ("timed-gzip", "path-1", 2),
        ("timed-gzip", "path-2", 1),
        ("timed-gzip", "path-2", 2),
        ("claude", "path-1", 1),
        ("claude", "path-1", 2),
        ("claude", "path-1", 3),
        ("claude", "path-2", 1),
        ("claude", "path-2", 2),
        ("claude", "path-2", 3),
        ("series", "path-2", 1),
        ("series", "path-2", 2),
        ("series", "path-2", 3),
        ("series", "path-2", 4),
    ]
    # The wake and the stream routes on path 1. Path 2 has no wake, and it
    # has the series.
    assert asked_1 == ["/hello"] + ["/stream/timed"] * 4 + ["/stream/claude"] * 3
    assert asked_2 == ["/stream/timed"] * 4 + ["/stream/claude"] * 7
    assert all(row["kind"] == "stream" for row in lines[1:])


def test_the_times_of_the_lines_follow_the_order_of_the_run(tmp_path: Path) -> None:
    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                timed_runs=1,
                gzip_runs=1,
                claude_calls=1,
                series_calls=1,
            ),
        )

    times = [row["time"] for row in lines]
    assert times == sorted(times)


def test_the_wake_sends_one_hello_request_and_waits_for_the_answer(
    tmp_path: Path,
) -> None:
    asleep = FakeInstance("render", wake_s=0.4, upstream_ms="398")

    def play(asked: Asked) -> Reply | Stream:
        return asleep.answer() if asked.target == "/hello" else timed_stream()

    with path_stub(play) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address, timed_runs=1))
        targets = path_1.targets()

    assert targets == ["/hello", "/stream/timed"]
    wake = lines[0]
    assert (wake["step"], wake["path"], wake["request"]) == ("wake", "path-1", 1)
    assert (wake["status"], wake["kind"], wake["hello"]) == (200, "hello", True)
    assert wake["request_ms"] >= 400
    assert (wake["request_count"], wake["x_upstream_ms"]) == (1, 398)
    assert wake["uptime_s"] < 0.4
    assert (wake["content_type"], wake["content_encoding"]) == (
        "application/json",
        None,
    )
    assert set(wake) == WAKE_FIELDS


def test_the_wake_records_two_numbers_of_the_hello_answer_and_no_text(
    tmp_path: Path,
) -> None:
    # A hello answer with the right form, and with texts that no line may hold.
    hostile = FakeInstance(
        "render", imports={"fastapi": MARKER, "anthropic": "ok", "psycopg": "ok"}
    )
    hostile.instance_id = f"unit.example.com {MARKER}"

    with path_stub(lambda asked: hostile.answer()) as path_1:
        results = tmp_path / "results.jsonl"
        (wake,) = run(tmp_path, quick(path_1=path_1.address))
        text = results.read_text()

    assert (wake["kind"], wake["hello"], wake["request_count"]) == ("hello", True, 1)
    assert MARKER not in text and "example.com" not in text
    assert set(wake) == WAKE_FIELDS


def test_the_wake_has_its_own_time_limit(tmp_path: Path) -> None:
    asleep = FakeInstance("render", wake_s=5.0)

    with path_stub(lambda asked: asleep.answer()) as path_1:
        started = time.monotonic()
        lines = run(
            tmp_path, quick(path_1=path_1.address, timed_runs=1, wake_budget_s=0.3)
        )
        took = time.monotonic() - started
        targets = path_1.targets()

    assert targets == ["/hello"]
    assert [(row["step"], row["kind"]) for row in lines] == [("wake", "timeout")]
    assert took < 2


def test_with_no_hello_answer_from_the_wake_the_run_stops_with_no_stream_request(
    tmp_path: Path,
) -> None:
    said: list[str] = []
    results = tmp_path / "results.jsonl"

    with (
        path_stub(lambda asked: json_reply({"detail": "down"}, 502)) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        done = measure_streams(
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                timed_runs=1,
                claude_calls=1,
                series_calls=1,
            ),
            results,
            say=said.append,
        )
        asked_1, asked_2 = path_1.targets(), path_2.targets()

    assert done is False
    # One `GET /hello`, with no second try, and nothing else.
    assert asked_1 == ["/hello"]
    assert asked_2 == []
    assert len(results.read_text().splitlines()) == 1
    assert any("no hello answer" in text for text in said)


def test_a_run_with_no_address_of_path_1_has_no_wake(tmp_path: Path) -> None:
    with path_stub(unit("python-worker")) as path_2:
        lines = run(tmp_path, quick(path_2=path_2.address, timed_runs=1))
        targets = path_2.targets()

    assert targets == ["/stream/timed"]
    assert [row["step"] for row in lines] == ["timed"]


def test_a_run_with_no_address_of_path_2_has_no_series(tmp_path: Path) -> None:
    with path_stub(unit("render")) as path_1:
        lines = run(
            tmp_path, quick(path_1=path_1.address, claude_calls=1, series_calls=5)
        )

    assert [row["step"] for row in lines] == ["wake", "claude"]


def _starts(server_requests: list[Asked], target: str) -> list[float]:
    return [asked.started for asked in server_requests if asked.target == target]


def test_the_20_calls_and_the_series_each_start_at_their_own_interval(
    tmp_path: Path,
) -> None:
    with path_stub(unit("python-worker")) as path_2:
        run(
            tmp_path,
            quick(
                path_2=path_2.address,
                claude_calls=4,
                series_calls=4,
                claude_every_s=0.3,
                series_every_s=0.15,
            ),
        )
        starts = _starts(path_2.requests, "/stream/claude")

    gaps = [later - earlier for earlier, later in itertools.pairwise(starts)]
    # The interval counts from the start of one call to the start of the next.
    assert all(0.28 <= gap <= 0.5 for gap in gaps[:3])
    assert all(0.13 <= gap <= 0.3 for gap in gaps[4:])


def test_a_call_that_takes_longer_than_the_interval_gets_the_next_call_at_once(
    tmp_path: Path,
) -> None:
    # 20 deltas with 20 ms between them: one call takes about 380 ms.
    slow = unit("python-worker", claude=lambda: claude_stream(gap_s=0.02))

    with path_stub(slow) as path_2:
        run(tmp_path, quick(path_2=path_2.address, claude_calls=3, claude_every_s=0.1))
        asked = path_2.requests

    for earlier, later in itertools.pairwise(asked):
        assert earlier.ended is not None
        assert 0 <= later.started - earlier.ended <= 0.15


def test_no_two_calls_of_a_run_are_open_at_the_same_time(tmp_path: Path) -> None:
    def a_unit(hello: str):
        return unit(
            hello,
            timed=lambda: timed_stream(gap_s=0.005),
            claude=lambda: claude_stream(gap_s=0.005),
        )

    with (
        path_stub(a_unit("render")) as path_1,
        path_stub(a_unit("python-worker")) as path_2,
    ):
        run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                timed_runs=2,
                gzip_runs=2,
                claude_calls=3,
                series_calls=3,
            ),
        )
        time.sleep(0.05)
        asked = sorted(path_1.requests + path_2.requests, key=lambda a: a.started)

    assert len(asked) == 18
    for earlier, later in itertools.pairwise(asked):
        assert earlier.ended is not None
        assert earlier.ended <= later.started


# The guard of the spend: one run sends 140 calls to the Claude stream at most.


def test_the_call_limit_is_140_and_the_default_run_plans_exactly_that() -> None:
    assert CLAUDE_CALL_LIMIT == 140
    both = StreamSettings(path_1="http://one.example", path_2="http://two.example")
    # 20 on path 1, 20 on path 2 and 100 in the series.
    assert planned_claude_calls(both) == 140


def test_no_setting_of_a_run_holds_the_call_limit() -> None:
    fields = set(StreamSettings.__dataclass_fields__)

    assert fields == {
        "path_1",
        "path_2",
        "timed_runs",
        "gzip_runs",
        "claude_calls",
        "series_calls",
        "claude_every_s",
        "series_every_s",
        "wake_budget_s",
        "stream_budget_s",
    }


@pytest.mark.parametrize(
    "counts",
    [
        {"claude_calls": 21, "series_calls": 100},
        {"claude_calls": 20, "series_calls": 101},
        {"claude_calls": 71, "series_calls": 0},
        {"claude_calls": 0, "series_calls": 141},
    ],
)
def test_a_run_that_would_send_more_than_140_calls_is_refused_with_no_request(
    tmp_path: Path, counts: dict[str, int]
) -> None:
    results = tmp_path / "results.jsonl"

    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        settings = quick(
            path_1=path_1.address, path_2=path_2.address, timed_runs=1, **counts
        )
        with pytest.raises(OverTheCallLimit, match="140"):
            measure_streams(settings, results, say=lambda text: None)
        time.sleep(0.05)
        asked = path_1.requests + path_2.requests

    # Not one request: no wake, no timed stream and no call.
    assert asked == []
    assert not results.exists()


def test_a_run_of_exactly_140_calls_is_sent_and_sends_no_call_more(
    tmp_path: Path,
) -> None:
    fast = {"claude": lambda: claude_stream(gap_s=0.0, deltas=2)}

    with (
        path_stub(unit("render", **fast)) as path_1,
        path_stub(unit("python-worker", **fast)) as path_2,
    ):
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                claude_calls=20,
                series_calls=100,
            ),
        )
        calls_1 = path_1.targets().count("/stream/claude")
        calls_2 = path_2.targets().count("/stream/claude")

    assert (calls_1, calls_2) == (20, 120)
    assert len(of_step(lines, "claude")) == 40
    assert len(of_step(lines, "series")) == 100


def test_a_failed_call_gets_no_second_call(tmp_path: Path) -> None:
    refused = json_reply({"error": "api-error", "type": "overloaded_error"}, 502)

    with path_stub(unit("python-worker", claude=lambda: refused)) as path_2:
        lines = run(tmp_path, quick(path_2=path_2.address, claude_calls=3))
        calls = path_2.targets().count("/stream/claude")

    # Three planned calls give three requests: a failure is one recorded failure.
    assert calls == 3
    assert [row["kind"] for row in lines] == ["api-error"] * 3


def test_the_count_of_the_run_lets_140_calls_out_and_stops_call_141() -> None:
    budget = CallBudget()
    for _ in range(140):
        budget.take()

    with pytest.raises(OverTheCallLimit):
        budget.take()

    assert budget.sent == 140


def test_the_count_stops_the_run_at_140_calls_when_the_plan_check_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The second guard must hold alone. So this check takes the first
    # guard away, and it asks for 141 calls.
    monkeypatch.setattr(streams, "refuse_over_the_limit", lambda settings: None)
    fast = unit("python-worker", claude=lambda: claude_stream(gap_s=0.0, deltas=2))
    results = tmp_path / "results.jsonl"

    with path_stub(fast) as path_2:
        with pytest.raises(OverTheCallLimit):
            measure_streams(
                quick(path_2=path_2.address, claude_calls=41, series_calls=100),
                results,
                say=lambda text: None,
            )
        time.sleep(0.05)
        calls = path_2.targets().count("/stream/claude")

    assert calls == 140
    assert len(results.read_text().splitlines()) == 140


def test_a_trial_with_no_call_to_the_claude_stream_is_possible(tmp_path: Path) -> None:
    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address, path_2=path_2.address, timed_runs=1, gzip_runs=1
            ),
        )
        asked = path_1.targets() + path_2.targets()

    assert "/stream/claude" not in asked
    assert [row["step"] for row in lines] == [
        "wake",
        "timed",
        "timed",
        "timed-gzip",
        "timed-gzip",
    ]


def test_a_count_under_zero_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        measure_streams(
            quick(path_2="http://127.0.0.1:9", claude_calls=-200, series_calls=141),
            tmp_path / "results.jsonl",
            say=lambda text: None,
        )
