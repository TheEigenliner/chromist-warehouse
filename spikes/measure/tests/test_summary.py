"""Checks of the summary, fed with recorded lines and no request.

The lines here are written by hand in the form of the results file. The
expected verdicts come from section 6 of the M0-3 spec.
"""

import json
import re

from recorded import (
    ALL_OK,
    COLD_INSIDE_THE_LIMIT,
    FOUR_RUNS,
    MB,
    line,
    not_hello,
    path_2_line,
)

from summary import render, summarize


def test_the_four_recorded_runs_get_pass_fail_not_valid_and_fail() -> None:
    summary = summarize(FOUR_RUNS)

    verdicts = [run.verdict for run in summary.paths["path-1"].runs]
    assert verdicts == ["pass", "fail", "not valid", "fail"]


def test_the_printed_summary_shows_the_four_verdicts_in_order() -> None:
    text = render(summarize(FOUR_RUNS))

    verdicts = re.findall(
        r"^ *run \d+: (pass|fail|warm, not valid)\b", text, flags=re.MULTILINE
    )
    assert verdicts == ["pass", "fail", "warm, not valid", "fail"]


def test_the_summary_reads_the_lines_of_a_results_file(tmp_path) -> None:
    from summary import read_lines

    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(row) + "\n" for row in FOUR_RUNS))

    summary = summarize(read_lines(results))

    assert [run.verdict for run in summary.paths["path-1"].runs] == [
        "pass",
        "fail",
        "not valid",
        "fail",
    ]


# --- The figures of path 1 ---------------------------------------------------


def checks_of(summary, path: str) -> dict[str, str]:
    return {check.name: check.verdict for check in summary.paths[path].checks}


def ten_cold_runs(**fields) -> list[dict]:
    """Ten valid cold runs of path 1, each inside every limit."""
    return [
        line(attempt=attempt, hello_ms=40_000.0 + attempt, uptime_s=3.0, **fields)
        for attempt in range(1, 11)
    ]


def test_the_wake_time_counts_the_valid_cold_runs_only() -> None:
    cold = summarize(FOUR_RUNS).paths["path-1"].cold

    # 42 s, 61 s and 30 s are valid cold runs. The warm run of 180 ms is not.
    assert (cold.count, cold.median_ms, cold.fastest_ms, cold.slowest_ms) == (
        3,
        42_000.0,
        30_000.0,
        61_000.0,
    )


def test_warm_runs_only_give_no_wake_time() -> None:
    warm_runs = [
        line(attempt=attempt, request_count=attempt, uptime_s=500.0)
        for attempt in (1, 2, 3)
    ]

    summary = summarize(warm_runs)

    path_1 = summary.paths["path-1"]
    assert [run.verdict for run in path_1.runs] == ["not valid"] * 3
    assert path_1.cold.count == 0
    assert path_1.cold.median_ms is None
    assert "no wake time" in render(summary)


def test_ten_cold_runs_inside_every_limit_pass_every_check_of_path_1() -> None:
    assert checks_of(summarize(ten_cold_runs()), "path-1") == {
        "the imports": "pass",
        "the number of runs": "pass",
        "the wake time": "pass",
        "the Worker can wait": "pass",
        "RAM": "pass",
    }


def test_fewer_than_the_wanted_runs_fail_the_number_of_runs() -> None:
    checks = checks_of(summarize(ten_cold_runs()[:9]), "path-1")

    assert checks["the number of runs"] == "fail"
    # No run broke a limit, and nine runs are too few for a pass.
    assert checks["the wake time"] == "no result"
    assert checks["the Worker can wait"] == "no result"
    assert checks["RAM"] == "no result"


def test_the_number_of_wanted_runs_is_a_setting() -> None:
    checks = checks_of(summarize(ten_cold_runs()[:3], wanted_runs=3), "path-1")

    assert checks["the number of runs"] == "pass"
    assert checks["the wake time"] == "pass"


def test_one_run_over_a_limit_fails_its_check_with_fewer_runs_too() -> None:
    checks = checks_of(summarize(FOUR_RUNS), "path-1")

    assert checks["the number of runs"] == "fail"
    assert checks["the wake time"] == "fail"
    assert checks["the Worker can wait"] == "fail"
    assert checks["RAM"] == "no result"


def test_the_limits_themselves_pass() -> None:
    runs = ten_cold_runs(rss_bytes=268_435_456)
    runs[0] = line(attempt=1, hello_ms=60_000.0, uptime_s=3.0, rss_bytes=268_435_456)

    checks = checks_of(summarize(runs), "path-1")

    assert checks["the wake time"] == "pass"
    assert checks["RAM"] == "pass"


def test_one_reading_over_the_ram_limit_fails_ram() -> None:
    runs = ten_cold_runs()
    runs[4] = line(attempt=5, hello_ms=40_000.0, uptime_s=3.0, rss_bytes=268_435_457)

    summary = summarize(runs)

    assert checks_of(summary, "path-1")["RAM"] == "fail"
    assert summary.paths["path-1"].runs[4].verdict == "fail"


def test_no_reading_of_the_memory_fails_ram() -> None:
    checks = checks_of(summarize(ten_cold_runs(rss_bytes=None)), "path-1")

    assert checks["RAM"] == "fail"


def test_a_library_that_is_not_ok_fails_the_imports() -> None:
    broken = {**ALL_OK, "psycopg": "ImportError"}
    runs = ten_cold_runs()
    runs[9] = line(attempt=10, hello_ms=40_000.0, uptime_s=3.0, imports=broken)

    assert checks_of(summarize(runs), "path-1")["the imports"] == "fail"


def test_a_run_with_no_hello_answer_is_not_valid_and_is_named() -> None:
    requests = [
        not_hello(attempt=1, request=n, kind="timeout", status=None) for n in (1, 2)
    ]

    summary = summarize(requests)

    run = summary.paths["path-1"].runs[0]
    assert run.verdict == "not valid"
    assert "run 1: no hello answer, not valid" in render(summary)
    assert summary.paths["path-1"].cold.count == 0


def test_the_burst_of_path_1_gives_the_warm_time_and_the_last_memory() -> None:
    burst = [
        line(
            phase="burst",
            attempt=None,
            request=n,
            hello_ms=ms,
            request_count=20 + n,
            uptime_s=900.0,
            rss_bytes=(100 + n) * MB,
        )
        for n, ms in ((1, 90.0), (2, 70.0), (3, 80.0), (4, 110.0))
    ]

    path_1 = summarize(COLD_INSIDE_THE_LIMIT + burst).paths["path-1"]

    assert (
        path_1.burst.count,
        path_1.burst.median_ms,
        path_1.burst.fastest_ms,
        path_1.burst.slowest_ms,
    ) == (4, 85.0, 70.0, 110.0)
    assert path_1.rss_after_burst == 104 * MB
    # A burst request is no run: it is never a cold run.
    assert len(path_1.runs) == 1


# --- The figures of path 2 ---------------------------------------------------


def test_a_run_of_path_2_counts_with_a_new_instance_and_with_an_old_one() -> None:
    runs = [
        path_2_line(attempt=1, hello_ms=900.0, request_count=1),
        path_2_line(attempt=2, hello_ms=200.0, request_count=2),
        path_2_line(attempt=3, hello_ms=400.0, request_count=1),
    ]

    path_2 = summarize(runs).paths["path-2"]

    assert [run.verdict for run in path_2.runs] == ["pass", "pass", "pass"]
    assert path_2.cold.count == 3
    assert path_2.cold.median_ms == 400.0
    assert path_2.new_instances == 2
    assert checks_of(summarize(runs), "path-2") == {
        "the imports": "pass",
        "the first request after idle": "pass",
        "the CPU limit": "pass",
        "RAM": "pass",
    }


def test_one_request_of_path_2_over_3_seconds_fails() -> None:
    runs = [
        path_2_line(attempt=1, hello_ms=3_000.0),
        path_2_line(attempt=2, hello_ms=3_001.0),
    ]

    summary = summarize(runs)

    assert [run.verdict for run in summary.paths["path-2"].runs] == ["pass", "fail"]
    assert checks_of(summary, "path-2")["the first request after idle"] == "fail"


def test_an_attempt_of_path_2_with_no_hello_answer_fails() -> None:
    runs = [not_hello(path="path-2", attempt=1, kind="timeout", status=None)]

    summary = summarize(runs)

    assert summary.paths["path-2"].runs[0].verdict == "fail"
    assert checks_of(summary, "path-2")["the first request after idle"] == "fail"


def test_an_error_1102_in_the_burst_fails_the_cpu_limit() -> None:
    lines = [
        path_2_line(attempt=1),
        not_hello(
            path="path-2",
            phase="burst",
            attempt=None,
            request=7,
            status=503,
            kind="error-1102",
            cf_error=1102,
        ),
    ]

    checks = checks_of(summarize(lines), "path-2")

    assert checks["the CPU limit"] == "fail"
    # Error 1102 reports the CPU limit and the memory limit alike.
    assert checks["RAM"] == "no result"


def test_a_missing_library_fails_the_imports_of_path_2() -> None:
    runs = [path_2_line(attempt=1, imports={"fastapi": "ok"})]

    assert checks_of(summarize(runs), "path-2")["the imports"] == "fail"


def test_a_path_with_no_line_has_no_summary() -> None:
    summary = summarize([path_2_line(attempt=1)])

    assert list(summary.paths) == ["path-2"]


def test_the_printed_summary_gives_each_figure_and_each_verdict() -> None:
    text = render(summarize(ten_cold_runs() + [path_2_line(attempt=1)]))

    assert (
        "cold runs: 10 runs, median 40005.5 ms, fastest 40001.0 ms, slowest 40010.0 ms"
        in text
    )
    assert "the wake time: pass" in text
    assert "the first request after idle: pass" in text
    assert "new instance in 0 of 1 attempts" in text


def test_the_printed_summary_names_the_limits_of_the_spec() -> None:
    text = render(summarize(ten_cold_runs() + [path_2_line(attempt=1)]))

    assert "the wake time: pass (60 seconds at most)" in text
    assert "RAM: pass (268,435,456 bytes at most)" in text
    assert "the first request after idle: pass (3 seconds at most)" in text
    assert "runs after the idle time: 1 runs, median 300.0 ms" in text


def test_a_wake_whose_first_answer_was_lost_is_not_valid_and_is_named() -> None:
    # The first request woke the service, and its answer did not arrive.
    # The service counted it, so the answer to the second request has 2.
    requests = [
        not_hello(attempt=1, request=1, kind="timeout", status=None),
        line(attempt=1, request=2, request_count=2, uptime_s=2.0, hello_ms=30_000.0),
    ]

    summary = summarize(requests)

    assert summary.paths["path-1"].runs[0].verdict == "not valid"
    assert summary.paths["path-1"].cold.count == 0
    assert "run 1: woke in this run with request_count 2, not valid" in render(summary)


def test_the_printed_summary_counts_the_responses_that_are_no_hello_answer() -> None:
    lines = FOUR_RUNS + [
        not_hello(phase="burst", attempt=None, request=1, kind="timeout", status=None),
        not_hello(phase="burst", attempt=None, request=2, kind="timeout", status=None),
        path_2_line(attempt=1),
    ]

    text = render(summarize(lines))

    assert "not a hello answer: 3 of 7 requests (error-status 1, timeout 2)" in text
    assert "not a hello answer: 0 of 1 requests" in text
