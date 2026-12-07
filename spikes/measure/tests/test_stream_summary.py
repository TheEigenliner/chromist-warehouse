"""Checks of the stream summary, fed with recorded lines and no request.

The lines are written by hand in the form of the results file. The
expected verdicts come from section 6 of the M0-4 spec.
"""

import pytest
from stream_recorded import (
    CLAUDE_END,
    HELD_BACK,
    claude_line,
    cut_short,
    error_1102,
    no_stream,
    numbered,
    timed_line,
    wake_line,
)

from stream_summary import render_streams, summarize_streams


def _check(lines: list[dict], name: str, path: str = "path-1") -> tuple[str, str]:
    """Give the verdict and the detail of one check of one path."""
    checks = summarize_streams(lines).paths[path].checks
    (found,) = [check for check in checks if check.name == name]
    return found.verdict, found.detail


NOT_BUFFERED = "the timed stream is not buffered"
WITH_GZIP = "the timed stream with gzip asked"
PASSES_THROUGH = "the Claude stream passes through"
CLAUDE_NOT_BUFFERED = "the Claude stream is not buffered"
SDK_STREAMS = "the SDK streams"


# The timed stream.


def test_ten_timed_streams_with_a_tick_every_250_ms_pass() -> None:
    lines = numbered([timed_line() for _ in range(10)])

    summary = summarize_streams(lines)

    runs = summary.paths["path-1"].timed
    assert [run.verdict for run in runs] == ["pass"] * 10
    assert (runs[0].spread_ms, runs[0].wide_gaps, runs[0].gaps) == (4750.0, 19, 19)
    assert _check(lines, NOT_BUFFERED)[0] == "pass"


def test_one_timed_stream_that_a_hop_held_back_fails_the_check() -> None:
    lines = numbered([timed_line() for _ in range(9)] + [timed_line(HELD_BACK)])

    summary = summarize_streams(lines)

    held = summary.paths["path-1"].timed[9]
    assert (held.verdict, held.spread_ms, held.wide_gaps) == ("fail", 0.0, 0)
    assert held.reasons == ["the spread", "the gaps"]
    verdict, detail = _check(lines, NOT_BUFFERED)
    assert verdict == "fail"
    assert "run 10" in detail


def test_the_two_rules_of_a_timed_stream_have_their_limits_at_3800_ms_and_15_gaps() -> (
    None
):
    # 15 gaps of 100 ms or more, 5 of them of exactly 100 ms, and 4 gaps of
    # 50 ms: a spread of exactly 3,800 ms.
    at_the_limits = timed_line([100.0] * 5 + [310.0] * 10 + [50.0] * 4)
    # 14 gaps of 100 ms or more, and a spread over 3,800 ms.
    too_few_gaps = timed_line([270.0] * 14 + [99.9] * 5)
    # A spread under 3,800 ms, with every gap wide.
    too_narrow = timed_line([199.9] * 19)

    runs = (
        summarize_streams(numbered([at_the_limits, too_few_gaps, too_narrow]))
        .paths["path-1"]
        .timed
    )

    assert [(run.verdict, run.reasons) for run in runs] == [
        ("pass", []),
        ("fail", ["the gaps"]),
        ("fail", ["the spread"]),
    ]
    assert (runs[0].spread_ms, runs[0].wide_gaps) == (3800.0, 15)
    assert runs[1].wide_gaps == 14


def test_a_timed_stream_with_fewer_than_20_ticks_fails_its_run() -> None:
    # Cut short after 17 ticks: a spread of 4,000 ms and 16 gaps of 250 ms.
    cut = cut_short(timed_line(), events=17)
    lines = numbered([timed_line() for _ in range(9)] + [cut])

    summary = summarize_streams(lines)

    run = summary.paths["path-1"].timed[9]
    assert (run.spread_ms, run.wide_gaps, run.ticks) == (4000.0, 16, 17)
    assert (run.verdict, run.reasons) == ("fail", ["the number of ticks"])
    assert _check(lines, NOT_BUFFERED)[0] == "fail"


def test_fewer_than_ten_timed_streams_with_no_broken_rule_give_no_result() -> None:
    lines = numbered([timed_line() for _ in range(9)])

    verdict, detail = _check(lines, NOT_BUFFERED)

    assert verdict == "no result"
    assert "9 runs" in detail


def test_a_timed_request_with_no_stream_fails_its_run() -> None:
    lines = numbered([timed_line() for _ in range(9)] + [no_stream()])

    summary = summarize_streams(lines)

    assert summary.paths["path-1"].timed[9].verdict == "fail"
    assert summary.paths["path-1"].timed[9].spread_ms is None
    assert _check(lines, NOT_BUFFERED)[0] == "fail"


def test_the_check_with_gzip_asked_is_judged_on_its_own_runs() -> None:
    plain = numbered([timed_line() for _ in range(10)])
    with_gzip = numbered(
        [timed_line(HELD_BACK, content_encoding="gzip") for _ in range(10)],
        step="timed-gzip",
    )

    lines = plain + with_gzip

    assert _check(lines, NOT_BUFFERED)[0] == "pass"
    assert _check(lines, WITH_GZIP)[0] == "fail"
    assert len(summarize_streams(lines).paths["path-1"].gzip) == 10


# The Claude stream passes through.


def test_twenty_whole_calls_pass_through() -> None:
    lines = numbered([claude_line() for _ in range(20)])

    summary = summarize_streams(lines)

    assert [call.through for call in summary.paths["path-1"].calls] == ["pass"] * 20
    assert _check(lines, PASSES_THROUGH)[0] == "pass"


@pytest.mark.parametrize(
    ("broken", "fault"),
    [
        (
            no_stream(step="claude", kind="api-error", error_type="overloaded_error"),
            "api-error overloaded_error",
        ),
        (error_1102(step="claude"), "error-1102"),
        (claude_line(content_type="application/json"), "the content type"),
        (
            claude_line(end={**CLAUDE_END, "stop_reason": "max_tokens"}),
            "stop_reason max_tokens",
        ),
        (claude_line(text_chars=0), "no text"),
        (cut_short(claude_line()), "cut short"),
        (
            claude_line(kind="error-event", end=None, error_type="overloaded_error"),
            "error event overloaded_error",
        ),
    ],
)
def test_one_call_that_breaks_a_rule_does_not_pass_through(
    broken: dict, fault: str
) -> None:
    lines = numbered([claude_line() for _ in range(19)] + [broken])

    summary = summarize_streams(lines)

    call = summary.paths["path-1"].calls[19]
    assert call.through == "fail"
    assert fault in call.faults
    verdict, detail = _check(lines, PASSES_THROUGH)
    assert verdict == "fail"
    assert "call 20" in detail


def test_deltas_that_arrive_out_of_order_do_not_pass_through() -> None:
    swapped = claude_line()
    swapped["events"][3], swapped["events"][4] = (
        swapped["events"][4],
        swapped["events"][3],
    )

    call = summarize_streams([swapped]).paths["path-1"].calls[0]

    assert (call.through, call.faults) == ("fail", ["the order of the deltas"])


def test_fewer_than_twenty_calls_with_no_broken_rule_give_no_result() -> None:
    lines = numbered([claude_line() for _ in range(3)])

    verdict, detail = _check(lines, PASSES_THROUGH)

    assert verdict == "no result"
    assert "3 calls" in detail


# The Claude stream is not buffered.


def test_a_call_is_a_valid_run_from_a_spread_of_500_ms_at_the_unit() -> None:
    # 19 gaps of 25 ms are 475 ms. 19 gaps of 40 ms are 760 ms. 5 gaps of
    # 100 ms are exactly 500 ms.
    lines = numbered(
        [
            claude_line(client_gap_ms=25.0, unit_gap_ms=25),
            claude_line(client_gap_ms=40.0, unit_gap_ms=40, deltas=20),
            claude_line(client_gap_ms=50.0, unit_gap_ms=100, deltas=6),
        ]
    )

    calls = summarize_streams(lines).paths["path-1"].calls

    assert [(call.buffering, call.unit_spread_ms) for call in calls] == [
        ("not valid", 475),
        ("pass", 760),
        ("pass", 500),
    ]
    # In the third call the spread at the client is 250 ms: exactly 50%.
    assert (calls[2].client_spread_ms, calls[2].share) == (250.0, 0.5)


def test_one_valid_run_under_50_percent_fails_the_check() -> None:
    held = claude_line(client_gap_ms=19.9, unit_gap_ms=40)
    lines = numbered([claude_line() for _ in range(19)] + [held])

    summary = summarize_streams(lines)

    call = summary.paths["path-1"].calls[19]
    assert call.buffering == "fail"
    assert call.share < 0.5
    verdict, detail = _check(lines, CLAUDE_NOT_BUFFERED)
    assert verdict == "fail"
    assert "call 20" in detail


def test_twenty_valid_runs_over_50_percent_pass_the_check() -> None:
    lines = numbered([claude_line() for _ in range(20)])

    verdict, detail = _check(lines, CLAUDE_NOT_BUFFERED)

    assert verdict == "pass"
    assert "20 valid runs" in detail


def test_fewer_than_twenty_calls_give_no_result_also_with_ten_valid_runs() -> None:
    lines = numbered([claude_line() for _ in range(12)])

    verdict, detail = _check(lines, CLAUDE_NOT_BUFFERED)

    assert verdict == "no result"
    assert "12 valid runs in 12 calls" in detail
    assert "the spec wants 20 calls" in detail


def test_a_run_that_is_not_valid_does_not_fail_the_check() -> None:
    fast = claude_line(client_gap_ms=0.0, unit_gap_ms=5)
    lines = numbered([claude_line() for _ in range(10)] + [fast] * 10)

    summary = summarize_streams(lines)

    assert summary.paths["path-1"].calls[10].buffering == "not valid"
    verdict, detail = _check(lines, CLAUDE_NOT_BUFFERED)
    assert verdict == "pass"
    assert "10 valid runs" in detail


def test_fewer_than_ten_valid_runs_give_no_result() -> None:
    fast = claude_line(client_gap_ms=5.0, unit_gap_ms=5)
    lines = numbered([claude_line() for _ in range(9)] + [fast] * 11)

    verdict, detail = _check(lines, CLAUDE_NOT_BUFFERED)

    assert verdict == "no result"
    assert "9 valid runs" in detail


def test_too_few_valid_runs_give_no_result_also_with_a_run_under_50_percent() -> None:
    held = claude_line(client_gap_ms=0.0, unit_gap_ms=40)
    lines = numbered([claude_line() for _ in range(8)] + [held])

    verdict, detail = _check(lines, CLAUDE_NOT_BUFFERED)

    assert verdict == "no result"
    assert "9 valid runs" in detail
    # The summary still names the run that is under 50%.
    assert "call 9" in detail


def test_the_series_decides_no_check_of_the_claude_stream() -> None:
    calls = numbered([claude_line() for _ in range(20)], path="path-2")
    series = numbered(
        [cut_short(claude_line(client_gap_ms=0.0)) for _ in range(5)],
        path="path-2",
        step="series",
    )

    lines = calls + series

    assert _check(lines, PASSES_THROUGH, "path-2")[0] == "pass"
    assert _check(lines, CLAUDE_NOT_BUFFERED, "path-2")[0] == "pass"
    assert len(summarize_streams(lines).paths["path-2"].calls) == 20


# The SDK streams.


def test_the_sdk_streams_when_one_call_of_path_2_ends_with_the_client_sdk() -> None:
    fetch_end = {**CLAUDE_END, "client": "fetch"}
    lines = numbered(
        [cut_short(claude_line()), claude_line(), claude_line(end=fetch_end)],
        path="path-2",
    )

    verdict, detail = _check(lines, SDK_STREAMS, "path-2")

    assert verdict == "pass"
    assert "1 of 3 calls" in detail


def test_the_sdk_does_not_stream_when_the_unit_runs_on_the_second_rung() -> None:
    fetch_end = {**CLAUDE_END, "client": "fetch"}
    lines = numbered([claude_line(end=fetch_end) for _ in range(20)], path="path-2")

    assert _check(lines, SDK_STREAMS, "path-2")[0] == "fail"


def test_the_sdk_check_has_no_result_when_no_call_ends_with_an_end_event() -> None:
    lines = numbered(
        [cut_short(claude_line()), no_stream(step="claude")], path="path-2"
    )

    assert _check(lines, SDK_STREAMS, "path-2")[0] == "no result"


def test_only_path_2_has_the_sdk_check() -> None:
    lines = numbered([claude_line() for _ in range(20)])
    lines += numbered([claude_line() for _ in range(20)], path="path-2")

    summary = summarize_streams(lines)

    names = {
        path: [check.name for check in found.checks]
        for path, found in summary.paths.items()
    }
    four = [NOT_BUFFERED, WITH_GZIP, PASSES_THROUGH, CLAUDE_NOT_BUFFERED]
    assert names == {"path-1": four, "path-2": [SDK_STREAMS] + four}


# CPU, as enforced: the client part.


def test_the_client_part_of_the_cpu_check_counts_error_1102_and_cut_short() -> None:
    lines = [wake_line()]
    lines += numbered([timed_line(), cut_short(timed_line())])
    lines += numbered([claude_line(), error_1102(step="claude"), claude_line()])

    summary = summarize_streams(lines)

    path_1 = summary.paths["path-1"]
    # Path 1: every request of the run counts.
    assert (path_1.stops.errors_1102, path_1.stops.cut_short) == (1, 1)
    assert path_1.stops.requests == 6


def test_on_path_2_the_20_calls_and_the_series_count_for_the_cpu_check() -> None:
    lines = numbered([cut_short(timed_line()), error_1102()], path="path-2")
    lines += numbered([claude_line(), cut_short(claude_line())], path="path-2")
    lines += numbered(
        [error_1102(), error_1102(), cut_short(claude_line()), claude_line()],
        path="path-2",
        step="series",
    )

    path_2 = summarize_streams(lines).paths["path-2"]

    assert (path_2.stops.errors_1102, path_2.stops.cut_short) == (2, 2)
    assert path_2.stops.requests == 6
    # The stops in the other steps are counted beside them.
    assert (path_2.other_stops.errors_1102, path_2.other_stops.cut_short) == (1, 1)


def test_an_error_of_the_claude_api_is_not_a_stop() -> None:
    lines = numbered(
        [
            claude_line(kind="error-event", end=None, error_type="overloaded_error"),
            no_stream(step="claude", kind="api-error", error_type="overloaded_error"),
        ],
        path="path-2",
    )

    stops = summarize_streams(lines).paths["path-2"].stops

    assert (stops.errors_1102, stops.cut_short, stops.requests) == (0, 0, 2)


# The figures with no pass or fail.


def test_the_figures_of_the_claude_stream_have_median_lowest_and_highest() -> None:
    lines = numbered(
        [
            claude_line(first_text_ms=500.0, end_ms=1300.0, deltas=20),
            claude_line(first_text_ms=700.0, end_ms=1900.0, deltas=30),
            claude_line(first_text_ms=600.0, end_ms=1500.0, deltas=10),
            no_stream(step="claude"),
        ]
    )

    figures = summarize_streams(lines).paths["path-1"].figures["claude"]

    def spread(name: str) -> tuple:
        found = figures[name]
        return (found.count, found.median, found.lowest, found.highest)

    assert spread("until the first text") == (3, 600.0, 500.0, 700.0)
    assert spread("until the end") == (3, 1500.0, 1300.0, 1900.0)
    assert spread("delta events") == (3, 20, 10, 30)
    # 40 ms a gap at the unit: 19, 29 and 9 gaps.
    assert spread("the spread at the unit") == (3, 760, 360, 1160)


def test_the_series_has_its_own_figures() -> None:
    lines = numbered([claude_line(first_text_ms=500.0)], path="path-2")
    lines += numbered(
        [claude_line(first_text_ms=900.0), claude_line(first_text_ms=1100.0)],
        path="path-2",
        step="series",
    )

    figures = summarize_streams(lines).paths["path-2"].figures

    assert figures["claude"]["until the first text"].median == 500.0
    assert figures["series"]["until the first text"].median == 1000.0


def test_the_summary_counts_the_content_encodings_and_the_kinds_of_each_step() -> None:
    lines = numbered([timed_line(), timed_line()])
    lines += numbered(
        [timed_line(content_encoding="gzip"), timed_line(), no_stream()],
        step="timed-gzip",
    )

    path_1 = summarize_streams(lines).paths["path-1"]

    assert path_1.encodings == {
        "timed": {"none": 2},
        "timed-gzip": {"gzip": 1, "none": 2},
    }
    assert path_1.kinds == {
        "timed": {"stream": 2},
        "timed-gzip": {"stream": 2, "error-status": 1},
    }


def test_the_summary_gives_x_upstream_ms_of_path_1_for_each_step() -> None:
    lines = [wake_line(x_upstream_ms=47_900)]
    lines += numbered([timed_line(x_upstream_ms=value) for value in (4800, 4760, 4790)])
    lines += numbered([claude_line(x_upstream_ms=1500), claude_line()])

    upstream = summarize_streams(lines).paths["path-1"].upstream

    assert (upstream["wake"].count, upstream["wake"].median) == (1, 47_900)
    found = upstream["timed"]
    assert (found.count, found.median, found.lowest, found.highest) == (
        3,
        4790,
        4760,
        4800,
    )
    assert upstream["claude"].count == 1


def test_the_token_usage_gives_the_spend_at_the_prices_of_the_spec() -> None:
    lines = numbered([claude_line(), claude_line(), cut_short(claude_line())])
    lines += numbered([claude_line()], path="path-2")
    lines += numbered([claude_line(), no_stream()], path="path-2", step="series")

    summary = summarize_streams(lines)

    usage = summary.paths["path-1"].usage
    assert (usage.calls, usage.with_usage) == (3, 2)
    assert (usage.input_tokens, usage.output_tokens) == (48, 374)
    # US$0.10 and US$0.50 for each million tokens.
    assert usage.spend_usd == pytest.approx(48 * 0.10e-6 + 374 * 0.50e-6)
    total = summary.usage
    assert (total.calls, total.with_usage) == (6, 4)
    assert (total.input_tokens, total.output_tokens) == (96, 748)
    assert total.spend_usd == pytest.approx(0.0003836)


# The printed summary.


def _printed() -> str:
    """A run with a line for each verdict that the summary can print."""
    lines = [wake_line()]
    lines += numbered([timed_line() for _ in range(10)])
    lines += numbered(
        [timed_line(HELD_BACK, content_encoding="gzip")]
        + [timed_line(content_encoding="gzip") for _ in range(9)],
        step="timed-gzip",
    )
    lines += numbered(
        [claude_line() for _ in range(8)]
        + [claude_line(client_gap_ms=0.0, unit_gap_ms=5), cut_short(claude_line())]
    )
    lines += numbered([claude_line() for _ in range(20)], path="path-2")
    lines += numbered([claude_line(), error_1102()], path="path-2", step="series")
    return render_streams(summarize_streams(lines))


def test_the_printed_summary_shows_each_verdict_from_a_line_that_shows_it() -> None:
    text = _printed()

    assert "Summary of 53 recorded requests" in text
    assert "path 1, Render behind the pass-through Worker" in text
    assert "path 2, the Python Worker" in text
    # Pass: the ten timed streams. Fail: the held stream with gzip asked.
    assert "    the timed stream is not buffered: pass" in text
    assert "    the timed stream with gzip asked: fail (failed in run 1)" in text
    assert "    run 1: fail (the spread, the gaps)" in text
    # Not valid: the call with a spread of 95 ms at the unit.
    assert "call 9: passes through. not buffered: not valid" in text
    # Cut short: the call that ended with no `end` event.
    assert "call 10: does not pass through (cut short)" in text
    assert "    the Claude stream passes through: fail (failed in call 10)" in text
    # No result: eight valid runs in ten calls.
    assert "    the Claude stream is not buffered: no result (8 valid runs" in text
    assert "    the SDK streams: pass (20 of 20 calls" in text


def test_the_printed_summary_gives_the_client_part_of_the_cpu_check() -> None:
    text = _printed()

    assert (
        "CPU, as enforced, the client part: 0 requests got Error 1102 and "
        "1 responses are cut short, in the 31 requests of the run" in text
    )
    assert (
        "CPU, as enforced, the client part: 1 requests got Error 1102 and "
        "0 responses are cut short, in the 22 calls of the Claude stream "
        "and of the series" in text
    )
    assert "CPU, as published: the script cannot judge it" in text
    assert "dashboard" in text


def test_the_printed_summary_gives_the_figures_with_no_pass_or_fail() -> None:
    text = _printed()

    assert "the wake: hello answer after 48001.0 ms" in text
    assert "until the first text: median 600 ms, lowest 600 ms" in text
    assert "delta events: median 20, lowest 20, highest 20" in text
    assert "the spread at the unit: median 760 ms" in text
    assert "timed-gzip: gzip 10" in text
    assert "x-upstream-ms" in text
    # On path 2 the request with Error 1102 gave no usage.
    assert "token usage: 21 of 22 calls gave their usage" in text
    assert "US$0.10 and US$0.50 for each million tokens" in text
    assert "the limit of one run is 140" in text


def test_a_path_with_no_line_gets_no_summary() -> None:
    summary = summarize_streams(numbered([timed_line()], path="path-2"))

    assert list(summary.paths) == ["path-2"]
    assert "path 1" not in render_streams(summary)


def test_a_failed_wake_is_named_in_the_summary() -> None:
    wake = wake_line(status=None, kind="timeout", hello=False, request_ms=180_000.0)

    text = render_streams(summarize_streams([wake]))

    assert "the wake: no hello answer (timeout, no status)" in text
