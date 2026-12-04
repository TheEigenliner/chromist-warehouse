"""Checks of the measurement at its one seam: `GET /hello` over HTTP.

Each test puts a local stub where a deployed unit will stand. The tests
read the results file, which is what the script gives to the owner.
"""

import socket
import time
from datetime import datetime
from pathlib import Path

import pytest
from stubs import (
    PATH_1_IMPORTS,
    FakeInstance,
    Reply,
    asleep,
    quick,
    run,
    stub,
    warm,
)

RECORDED_FIELDS = {
    "time",
    "phase",
    "attempt",
    "request",
    "path",
    "status",
    "kind",
    "hello",
    "cf_error",
    "first_response_ms",
    "request_ms",
    "hello_ms",
    "x_upstream_ms",
    "instance_id",
    "request_count",
    "uptime_s",
    "rss_bytes",
    "imports",
}


def test_one_request_gives_one_line_with_the_recorded_fields(tmp_path: Path) -> None:
    instance = FakeInstance(
        "render", age_s=600.0, rss_bytes=123_456_789, upstream_ms="37"
    )
    before = time.time()

    with stub(lambda number: instance.answer()) as path_1:
        lines = run(tmp_path, quick(path_1=path_1.address))

    assert len(lines) == 1
    (line,) = lines
    assert set(line) == RECORDED_FIELDS
    assert line["phase"] == "after-idle"
    assert (line["attempt"], line["request"]) == (1, 1)
    assert line["path"] == "path-1"
    assert (line["status"], line["kind"], line["hello"]) == (200, "hello", True)
    assert line["cf_error"] is None
    assert line["x_upstream_ms"] == 37
    assert line["instance_id"] == instance.instance_id
    assert line["request_count"] == 1
    assert 600.0 <= line["uptime_s"] < 610.0
    assert line["rss_bytes"] == 123_456_789
    assert line["imports"] == PATH_1_IMPORTS
    assert 0 < line["first_response_ms"] <= line["request_ms"] < 2_000
    # The first request of a run starts the clock of the hello answer.
    assert line["hello_ms"] == line["request_ms"]
    assert line["time"].endswith("Z")
    recorded_at = datetime.fromisoformat(line["time"])
    assert before - 1 <= recorded_at.timestamp() <= time.time() + 1


def test_it_records_no_other_header_no_address_and_no_host_name(tmp_path: Path) -> None:
    def play(number: int) -> Reply:
        reply = FakeInstance("render").answer()
        reply.headers["x-other-header"] = "not-for-the-file"
        reply.headers["server"] = "stub-server-name"
        return reply

    with stub(play) as path_1, stub(warm("python-worker")) as path_2:
        run(tmp_path, quick(path_1=path_1.address, path_2=path_2.address, burst=2))

    text = (tmp_path / "results.jsonl").read_text()
    assert "not-for-the-file" not in text
    assert "stub-server-name" not in text
    assert "127.0.0.1" not in text
    assert "localhost" not in text
    assert socket.gethostname() not in text


def test_an_attempt_waits_the_idle_time_then_asks_path_1_and_then_path_2(
    tmp_path: Path,
) -> None:
    idle_s = 0.3
    started = time.monotonic()

    with stub(warm("render")) as path_1, stub(warm("python-worker")) as path_2:
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                idle_s=idle_s,
                max_attempts=3,
            ),
        )
        at_1 = [at for at, _, _ in path_1.requests]
        at_2 = [at for at, _, _ in path_2.requests]
        targets = {target for _, _, target in path_1.requests + path_2.requests}

    assert targets == {"/hello"}
    assert len(at_1) == len(at_2) == 3
    # No request to either path during an idle time.
    assert at_1[0] - started >= idle_s
    for attempt in (1, 2):
        assert at_1[attempt] - at_2[attempt - 1] >= idle_s
    # Path 1 first, and path 2 after it.
    for attempt in range(3):
        assert at_1[attempt] < at_2[attempt]
    assert [(line["attempt"], line["path"]) for line in lines] == [
        (1, "path-1"),
        (1, "path-2"),
        (2, "path-1"),
        (2, "path-2"),
        (3, "path-1"),
        (3, "path-2"),
    ]


def test_the_attempts_stop_at_the_wanted_number_of_valid_cold_runs(
    tmp_path: Path,
) -> None:
    with stub(asleep("render")) as path_1, stub(warm("python-worker")) as path_2:
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                wanted_runs=2,
                max_attempts=5,
            ),
        )

    assert [line["attempt"] for line in lines if line["path"] == "path-1"] == [1, 2]
    # Every attempt gives one request to path 2.
    assert [line["attempt"] for line in lines if line["path"] == "path-2"] == [1, 2]
    for line in lines:
        if line["path"] == "path-1":
            assert line["request_count"] == 1
            assert line["uptime_s"] < line["hello_ms"] / 1000


def test_warm_runs_do_not_count_and_the_attempts_stop_at_the_highest_number(
    tmp_path: Path,
) -> None:
    with stub(warm("render")) as path_1:
        lines = run(
            tmp_path, quick(path_1=path_1.address, wanted_runs=2, max_attempts=4)
        )

    assert [line["attempt"] for line in lines] == [1, 2, 3, 4]
    # The first request of an instance that ran already is still a warm run.
    assert lines[0]["request_count"] == 1
    assert lines[0]["uptime_s"] > lines[0]["hello_ms"] / 1000


def test_a_warm_run_between_cold_runs_costs_one_more_attempt(tmp_path: Path) -> None:
    running = FakeInstance("render")

    def play(number: int) -> Reply:
        # Somebody else woke the service before attempt 2.
        if number == 2:
            return running.answer()
        return FakeInstance("render", wake_s=0.05).answer()

    with stub(play) as path_1:
        lines = run(
            tmp_path, quick(path_1=path_1.address, wanted_runs=2, max_attempts=5)
        )

    assert [line["attempt"] for line in lines] == [1, 2, 3]


def test_the_burst_follows_the_last_attempt_on_each_path(tmp_path: Path) -> None:
    with stub(warm("render")) as path_1, stub(warm("python-worker")) as path_2:
        lines = run(
            tmp_path,
            quick(
                path_1=path_1.address,
                path_2=path_2.address,
                max_attempts=2,
                burst=3,
            ),
        )

    assert [(line["phase"], line["path"]) for line in lines[:4]] == [
        ("after-idle", "path-1"),
        ("after-idle", "path-2"),
        ("after-idle", "path-1"),
        ("after-idle", "path-2"),
    ]
    burst = lines[4:]
    assert [(line["phase"], line["path"], line["request"]) for line in burst] == [
        ("burst", "path-1", 1),
        ("burst", "path-1", 2),
        ("burst", "path-1", 3),
        ("burst", "path-2", 1),
        ("burst", "path-2", 2),
        ("burst", "path-2", 3),
    ]
    assert all(line["attempt"] is None for line in burst)
    assert all(
        line["hello"] and line["hello_ms"] == line["request_ms"] for line in burst
    )
    assert [line["request_count"] for line in burst if line["path"] == "path-1"] == [
        3,
        4,
        5,
    ]


@pytest.mark.parametrize(
    ("which", "hello_path", "recorded"),
    [("path_1", "render", "path-1"), ("path_2", "python-worker", "path-2")],
)
def test_the_script_runs_with_the_address_of_one_path_only(
    tmp_path: Path, which: str, hello_path: str, recorded: str
) -> None:
    with stub(warm(hello_path)) as only:
        lines = run(tmp_path, quick(**{which: only.address}, max_attempts=2, burst=2))

    assert [line["path"] for line in lines] == [recorded] * 4
    assert all(line["hello"] for line in lines)
