"""The summary of a results file of the stream measurement. It makes no request.

It reads the recorded lines and judges each run, each call and each check
that the script can judge. The limits are those of section 6 of the M0-4
spec, and they were set before the run. The script judges no card request
and no dashboard figure: the CPU time of an invocation is on the dashboard
of Cloudflare only.
"""

import itertools
import statistics
from dataclasses import dataclass, field

from record import (
    API_ERROR,
    CLAUDE,
    CLAUDE_CALL_LIMIT,
    CUT_SHORT,
    ERROR_1102,
    ERROR_EVENT,
    PATH_1,
    PATH_2,
    SERIES,
    STREAM,
    TIMED,
    TIMED_GZIP,
    WAKE,
)
from summary import FAIL, NO_RESULT, NOT_VALID, PASS, PATH_TITLES, Check

# The limits of the spec, section 6.
TIMED_SPREAD_LIMIT_MS = 3_800
WIDE_GAP_MS = 100
WIDE_GAPS_WANTED = 15
VALID_UNIT_SPREAD_MS = 500
CLIENT_SHARE_LIMIT = 0.5
WANTED_TIMED_RUNS = 10
WANTED_CALLS = 20
WANTED_VALID_RUNS = 10

# The prices of the spec, section 5, in US$ for each million tokens.
INPUT_USD_PER_MILLION = 0.10
OUTPUT_USD_PER_MILLION = 0.50

# The names of the checks of section 6 that the script can judge.
TIMED_NOT_BUFFERED = "the timed stream is not buffered"
TIMED_WITH_GZIP = "the timed stream with gzip asked"
PASSES_THROUGH = "the Claude stream passes through"
CLAUDE_NOT_BUFFERED = "the Claude stream is not buffered"
SDK_STREAMS = "the SDK streams"

# The two rules of a timed stream. A run that breaks one holds its name.
# Both rules count the 19 gaps of 20 ticks, so a run needs its 20 ticks.
THE_SPREAD = "the spread"
THE_GAPS = "the gaps"
THE_TICKS = "the number of ticks"
TICKS_OF_A_RUN = 20

STEP_TITLES = {
    TIMED: "the timed stream",
    TIMED_GZIP: "the timed stream with gzip asked",
    CLAUDE: "the Claude stream",
    SERIES: "the series",
}

# The figures of the Claude stream that have no pass or fail.
FIRST_TEXT = "until the first text"
UNTIL_END = "until the end"
DELTA_EVENTS = "delta events"
UNIT_SPREAD = "the spread at the unit"


@dataclass
class TimedRun:
    """One timed stream, and what its tick events show."""

    request: int
    kind: str
    status: int | None
    verdict: str
    reasons: list[str]
    ticks: int
    spread_ms: float | None
    wide_gaps: int
    gaps: int


@dataclass
class ClaudeCall:
    """One call to the Claude stream, judged by two checks."""

    request: int
    # "The Claude stream passes through": pass, or fail with its faults.
    through: str
    faults: list[str]
    # "The Claude stream is not buffered": pass, fail or not valid.
    buffering: str
    unit_spread_ms: float | None
    client_spread_ms: float | None
    # The spread at the client as a share of the spread at the unit.
    share: float | None


@dataclass
class Figures:
    """The number of values, with their median, their lowest and their highest."""

    count: int = 0
    median: float | None = None
    lowest: float | None = None
    highest: float | None = None


@dataclass
class Stops:
    """What a caller can see of an invocation that Cloudflare stopped."""

    requests: int = 0
    errors_1102: int = 0
    cut_short: int = 0


@dataclass
class Usage:
    """The token usage of the calls to the Claude stream, and its spend."""

    calls: int = 0
    with_usage: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, other: "Usage") -> None:
        self.calls += other.calls
        self.with_usage += other.with_usage
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens

    @property
    def spend_usd(self) -> float:
        return (
            self.input_tokens * INPUT_USD_PER_MILLION
            + self.output_tokens * OUTPUT_USD_PER_MILLION
        ) / 1_000_000


@dataclass
class PathStreams:
    path: str
    requests: int = 0
    wake: dict | None = None
    timed: list[TimedRun] = field(default_factory=list)
    gzip: list[TimedRun] = field(default_factory=list)
    calls: list[ClaudeCall] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    # For each step, the number of answers of each kind.
    kinds: dict[str, dict[str, int]] = field(default_factory=dict)
    # For each step, the number of answers with each content encoding.
    encodings: dict[str, dict[str, int]] = field(default_factory=dict)
    # For the 20 calls and for the series, each figure by its name.
    figures: dict[str, dict[str, Figures]] = field(default_factory=dict)
    # For each step, `x-upstream-ms` of the requests that had the header.
    upstream: dict[str, Figures] = field(default_factory=dict)
    # The stops in the requests that decide "CPU, as enforced" on this path.
    stops: Stops = field(default_factory=Stops)
    # The stops in the other requests of the path.
    other_stops: Stops = field(default_factory=Stops)
    usage: Usage = field(default_factory=Usage)


@dataclass
class StreamSummary:
    requests: int = 0
    paths: dict[str, PathStreams] = field(default_factory=dict)
    usage: Usage = field(default_factory=Usage)


def _named(line: dict, name: str) -> list[dict]:
    return [event for event in line["events"] if event["name"] == name]


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _judge_timed(line: dict) -> TimedRun:
    """Judge one timed stream by the two rules of the spec.

    Both rules use the times at the client. A request with fewer than two
    tick events has no spread, so it breaks the rule of the spread. A run
    with another number of ticks than 20 fails too: it has not the 19 gaps
    that the rules count.
    """
    arrivals = [tick["client_ms"] for tick in _named(line, "tick")]
    # A recorded time has one decimal, and so has a gap.
    gaps = [
        round(later - earlier, 1) for earlier, later in itertools.pairwise(arrivals)
    ]
    spread = round(arrivals[-1] - arrivals[0], 1) if len(arrivals) >= 2 else None
    wide_gaps = sum(1 for gap in gaps if gap >= WIDE_GAP_MS)
    reasons = []
    if spread is None or spread < TIMED_SPREAD_LIMIT_MS:
        reasons.append(THE_SPREAD)
    if wide_gaps < WIDE_GAPS_WANTED:
        reasons.append(THE_GAPS)
    if len(arrivals) != TICKS_OF_A_RUN:
        reasons.append(THE_TICKS)
    return TimedRun(
        request=line["request"],
        kind=line["kind"],
        status=line["status"],
        verdict=FAIL if reasons else PASS,
        reasons=reasons,
        ticks=len(arrivals),
        spread_ms=spread,
        wide_gaps=wide_gaps,
        gaps=len(gaps),
    )


def _faults(line: dict) -> list[str]:
    """Name each rule of "the Claude stream passes through" that a call breaks."""
    kind = line["kind"]
    if kind == CUT_SHORT:
        return ["cut short"]
    if kind == ERROR_EVENT:
        return [f"error event {line['error_type']}"]
    if kind == API_ERROR:
        return [f"api-error {line['error_type']}"]
    if kind != STREAM:
        # No stream at all: an error status, Error 1102, no response.
        return [kind]
    # A response of the kind `stream` has HTTP 200 and its `end` event.
    faults = []
    if line["content_type"] != "text/event-stream":
        faults.append("the content type")
    deltas = _named(line, "delta")
    end = line["end"] or {}
    in_order = [delta["i"] for delta in deltas] == list(range(1, len(deltas) + 1))
    if not (deltas and in_order):
        faults.append("the order of the deltas")
    if end.get("stop_reason") != "end_turn":
        faults.append(f"stop_reason {end.get('stop_reason')}")
    if not line["text_chars"]:
        faults.append("no text")
    return faults


def _judge_call(line: dict) -> ClaudeCall:
    """Judge one call to the Claude stream.

    A call is a valid run when the spread at the unit is 500 ms or more.
    The spread at the unit is `unit_ms` of the last delta event. A valid
    run is not buffered when the spread at the client is 50% or more of it.
    """
    faults = _faults(line)
    deltas = _named(line, "delta")
    unit_spread = deltas[-1]["unit_ms"] if deltas else None
    if not _is_number(unit_spread):
        unit_spread = None
    client_spread = (
        round(deltas[-1]["client_ms"] - deltas[0]["client_ms"], 1) if deltas else None
    )
    share = None
    buffering = NOT_VALID
    if unit_spread is not None and unit_spread >= VALID_UNIT_SPREAD_MS:
        assert client_spread is not None
        share = client_spread / unit_spread
        buffering = PASS if share >= CLIENT_SHARE_LIMIT else FAIL
    return ClaudeCall(
        request=line["request"],
        through=FAIL if faults else PASS,
        faults=faults,
        buffering=buffering,
        unit_spread_ms=unit_spread,
        client_spread_ms=client_spread,
        share=share,
    )


def _numbers(found: list[int]) -> str:
    return ", ".join(map(str, found))


def _check_each(
    name: str, noun: str, failed: list[int], count: int, wanted: int
) -> Check:
    """Judge a check that every run, or every call, of a step must hold.

    One that breaks a rule is a fail. A pass needs the whole count of the
    spec. With fewer and no broken rule, the check has no result.
    """
    if failed:
        return Check(name, FAIL, f"failed in {noun} {_numbers(failed)}")
    if not count:
        return Check(name, NO_RESULT, f"no {noun}")
    if count < wanted:
        detail = f"{count} {noun}s are too few, and the spec wants {wanted}"
        return Check(name, NO_RESULT, detail)
    return Check(name, PASS, f"{count} {noun}s")


def _check_timed(name: str, runs: list[TimedRun]) -> Check:
    failed = [run.request for run in runs if run.verdict == FAIL]
    return _check_each(name, "run", failed, len(runs), WANTED_TIMED_RUNS)


def _check_passes_through(calls: list[ClaudeCall]) -> Check:
    failed = [call.request for call in calls if call.through == FAIL]
    return _check_each(PASSES_THROUGH, "call", failed, len(calls), WANTED_CALLS)


def _check_claude_not_buffered(calls: list[ClaudeCall]) -> Check:
    """Judge the valid runs of the 20 calls.

    Fewer than 10 valid runs give no result, also when one of them is
    under 50%: the summary then still names that run. A pass needs the 20
    calls, as the other checks need their whole count.
    """
    name = CLAUDE_NOT_BUFFERED
    valid = [call for call in calls if call.buffering != NOT_VALID]
    under = [call.request for call in valid if call.buffering == FAIL]
    count = f"{len(valid)} valid runs in {len(calls)} calls"
    under_text = f"under 50% in call {_numbers(under)}"
    if len(valid) < WANTED_VALID_RUNS:
        detail = f"{count} are too few, and the spec wants {WANTED_VALID_RUNS}"
        return Check(name, NO_RESULT, f"{detail}, {under_text}" if under else detail)
    if under:
        return Check(name, FAIL, f"{under_text}, {count}")
    if len(calls) < WANTED_CALLS:
        detail = f"{count}, and the spec wants {WANTED_CALLS} calls"
        return Check(name, NO_RESULT, detail)
    return Check(name, PASS, count)


def _check_sdk_streams(lines: list[dict]) -> Check:
    """Judge the rung of path 2 from `client` in the `end` events of the 20 calls."""
    name = SDK_STREAMS
    clients = [
        (line["end"] or {}).get("client") for line in lines if line["kind"] == STREAM
    ]
    with_sdk = clients.count("sdk")
    if with_sdk:
        return Check(
            name, PASS, f"{with_sdk} of {len(lines)} calls end with the client sdk"
        )
    if "fetch" in clients:
        return Check(name, FAIL, "the calls end with the client fetch, the second rung")
    return Check(name, NO_RESULT, "no call ends with an end event")


def _figures(values: list[float]) -> Figures:
    if not values:
        return Figures()
    return Figures(len(values), statistics.median(values), min(values), max(values))


def _recorded(lines: list[dict], field_name: str) -> list[float]:
    """Give the values of one field, from the lines that have one."""
    return [line[field_name] for line in lines if line[field_name] is not None]


def _claude_figures(lines: list[dict]) -> dict[str, Figures]:
    """The figures of the calls that ended with their `end` event."""
    whole = [line for line in lines if line["kind"] == STREAM]
    deltas = [_named(line, "delta") for line in whole]
    spreads = [found[-1]["unit_ms"] for found in deltas if found]
    return {
        FIRST_TEXT: _figures(_recorded(whole, "first_text_ms")),
        UNTIL_END: _figures(_recorded(whole, "end_ms")),
        DELTA_EVENTS: _figures([len(found) for found in deltas]),
        UNIT_SPREAD: _figures([spread for spread in spreads if _is_number(spread)]),
    }


def _counted(values: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts


def _stops(lines: list[dict]) -> Stops:
    return Stops(
        requests=len(lines),
        errors_1102=sum(1 for line in lines if line["cf_error"] == ERROR_1102),
        cut_short=sum(1 for line in lines if line["kind"] == CUT_SHORT),
    )


def _usage(lines: list[dict]) -> Usage:
    """Add the token usage of the calls. Only an `end` event carries it."""
    usage = Usage(calls=len(lines))
    for line in lines:
        end = line["end"] or {}
        tokens = (end.get("input_tokens"), end.get("output_tokens"))
        if all(isinstance(count, int) for count in tokens):
            usage.with_usage += 1
            usage.input_tokens += tokens[0]
            usage.output_tokens += tokens[1]
    return usage


def _summarize_path(path: str, lines: list[dict]) -> PathStreams:
    by_step: dict[str, list[dict]] = {}
    for line in sorted(lines, key=lambda line: line["request"]):
        by_step.setdefault(line["step"], []).append(line)
    found = PathStreams(path, requests=len(lines))
    wakes = by_step.get(WAKE, [])
    found.wake = wakes[0] if wakes else None
    found.timed = [_judge_timed(line) for line in by_step.get(TIMED, [])]
    found.gzip = [_judge_timed(line) for line in by_step.get(TIMED_GZIP, [])]
    calls = by_step.get(CLAUDE, [])
    found.calls = [_judge_call(line) for line in calls]
    if path == PATH_2:
        found.checks.append(_check_sdk_streams(calls))
    found.checks += [
        _check_timed(TIMED_NOT_BUFFERED, found.timed),
        _check_timed(TIMED_WITH_GZIP, found.gzip),
        _check_passes_through(found.calls),
        _check_claude_not_buffered(found.calls),
    ]
    for step in (TIMED, TIMED_GZIP, CLAUDE, SERIES):
        of_step = by_step.get(step)
        if not of_step:
            continue
        found.kinds[step] = _counted([line["kind"] for line in of_step])
        found.encodings[step] = _counted(
            [
                line["content_encoding"] or "none"
                for line in of_step
                if line["status"] is not None
            ]
        )
        if step in (CLAUDE, SERIES):
            found.figures[step] = _claude_figures(of_step)
    for step, of_step in by_step.items():
        values = _recorded(of_step, "x_upstream_ms")
        if values:
            found.upstream[step] = _figures(values)
    all_calls = calls + by_step.get(SERIES, [])
    # Path 1: no invocation of the pass-through Worker is stopped in the
    # run. Path 2: none is stopped in the 20 calls and in the series.
    if path == PATH_1:
        found.stops = _stops(lines)
    else:
        found.stops = _stops(all_calls)
        found.other_stops = _stops(
            [line for line in lines if line["step"] not in (CLAUDE, SERIES)]
        )
    found.usage = _usage(all_calls)
    return found


def is_stream_file(lines: list[dict]) -> bool:
    """Say whether the lines are those of a stream measurement."""
    return all("step" in line for line in lines)


def summarize_streams(lines: list[dict]) -> StreamSummary:
    """Judge the recorded lines. A path with no line gets no summary."""
    summary = StreamSummary(requests=len(lines))
    for path in (PATH_1, PATH_2):
        of_path = [line for line in lines if line["path"] == path]
        if of_path:
            found = _summarize_path(path, of_path)
            summary.paths[path] = found
            summary.usage.add(found.usage)
    return summary


def _num(value: float) -> str:
    """A whole number with no decimals, and any other number with one."""
    return f"{value:.0f}" if float(value).is_integer() else f"{value:.1f}"


def _status_text(status: int | None) -> str:
    return "no status" if status is None else f"HTTP {status}"


def _timed_text(run: TimedRun) -> str:
    verdict = f"fail ({', '.join(run.reasons)})" if run.reasons else PASS
    figures = []
    if run.kind == CUT_SHORT:
        figures.append("cut short")
    elif run.kind != STREAM:
        figures.append(f"{run.kind}, {_status_text(run.status)}")
    if run.spread_ms is None:
        figures.append(f"{run.ticks} tick events, so no spread")
    else:
        figures.append(f"spread {_num(run.spread_ms)} ms at the client")
        figures.append(
            f"{run.wide_gaps} of {run.gaps} gaps of {WIDE_GAP_MS} ms or more"
        )
    return f"    run {run.request}: {verdict}. " + ", ".join(figures)


def _call_text(call: ClaudeCall) -> str:
    if call.faults:
        through = f"does not pass through ({', '.join(call.faults)})"
    else:
        through = "passes through"
    if call.unit_spread_ms is None:
        buffering = f"{NOT_VALID}, no spread at the unit"
    elif call.share is None:
        buffering = (
            f"{NOT_VALID}, {_num(call.unit_spread_ms)} ms at the unit "
            f"is under {VALID_UNIT_SPREAD_MS} ms"
        )
    else:
        assert call.client_spread_ms is not None
        buffering = (
            f"{call.buffering}, {_num(call.client_spread_ms)} ms at the client is "
            f"{call.share:.0%} of {_num(call.unit_spread_ms)} ms at the unit"
        )
    return f"    call {call.request}: {through}. not buffered: {buffering}"


def _figures_text(figures: Figures, unit: str = "") -> str:
    if not figures.count:
        return "no value"
    assert figures.median is not None
    assert figures.lowest is not None and figures.highest is not None
    return (
        f"median {_num(figures.median)}{unit}, lowest {_num(figures.lowest)}{unit}, "
        f"highest {_num(figures.highest)}{unit}"
    )


def _counts_text(by_step: dict[str, dict[str, int]]) -> str:
    return ". ".join(
        f"{step}: " + ", ".join(f"{name} {count}" for name, count in counts.items())
        for step, counts in by_step.items()
    )


def _usage_text(usage: Usage) -> str:
    return (
        f"{usage.with_usage} of {usage.calls} calls gave their usage: "
        f"{usage.input_tokens} input tokens and {usage.output_tokens} output "
        f"tokens, US${usage.spend_usd:.6f}"
    )


def _wake_text(wake: dict) -> str:
    if wake["hello"]:
        return (
            f"  the wake: hello answer after {wake['request_ms']:.1f} ms "
            f"(request_count {wake['request_count']}, uptime_s {wake['uptime_s']})"
        )
    return (
        f"  the wake: no hello answer ({wake['kind']}, {_status_text(wake['status'])})"
    )


def _stops_text(found: PathStreams) -> list[str]:
    if found.path == PATH_1:
        scope = f"the {found.stops.requests} requests of the run"
    else:
        scope = (
            f"the {found.stops.requests} calls of the Claude stream and of the series"
        )
    client_part = (
        f"  CPU, as enforced, the client part: {found.stops.errors_1102} requests "
        f"got Error 1102 and {found.stops.cut_short} responses are cut short, "
        f"in {scope}"
    )
    rows = [client_part]
    other = found.other_stops
    if other.errors_1102 or other.cut_short:
        rows.append(
            f"    in the {other.requests} other requests: {other.errors_1102} "
            f"got Error 1102 and {other.cut_short} are cut short"
        )
    rows.append(
        "    The dashboard of Cloudflare gives the invocations that it counts "
        "as stopped, and the limit behind an Error 1102."
    )
    rows.append(
        "  CPU, as published: the script cannot judge it. The CPU time of "
        "each invocation is on the dashboard of Cloudflare."
    )
    return rows


def _path_text(found: PathStreams) -> list[str]:
    rows = ["", PATH_TITLES[found.path]]
    if found.wake is not None:
        rows.append(_wake_text(found.wake))
    for step, runs in ((TIMED, found.timed), (TIMED_GZIP, found.gzip)):
        if runs:
            rows.append(f"  {STEP_TITLES[step]}:")
            rows.extend(_timed_text(run) for run in runs)
    if found.calls:
        rows.append(f"  {STEP_TITLES[CLAUDE]}:")
        rows.extend(_call_text(call) for call in found.calls)
    for step, figures in found.figures.items():
        rows.append(f"  figures of {STEP_TITLES[step]}, with no pass or fail:")
        whole = figures[DELTA_EVENTS].count
        rows.append(f"    calls with an end event: {whole}")
        for name, unit in (
            (FIRST_TEXT, " ms"),
            (UNTIL_END, " ms"),
            (DELTA_EVENTS, ""),
            (UNIT_SPREAD, " ms"),
        ):
            rows.append(f"    {name}: {_figures_text(figures[name], unit)}")
    if found.kinds:
        rows.append(f"  kinds of the answers: {_counts_text(found.kinds)}")
        rows.append(f"  content encodings: {_counts_text(found.encodings)}")
    for step, figures in found.upstream.items():
        rows.append(
            f"  x-upstream-ms, {step}: {figures.count} requests, "
            f"{_figures_text(figures, ' ms')}"
        )
    if found.usage.calls:
        rows.append(f"  token usage: {_usage_text(found.usage)}")
    rows.extend(_stops_text(found))
    rows.append("  checks:")
    for check in found.checks:
        detail = f" ({check.detail})" if check.detail else ""
        rows.append(f"    {check.name}: {check.verdict}{detail}")
    return rows


def render_streams(summary: StreamSummary) -> str:
    """Give the summary as text for the terminal."""
    rows = [f"Summary of {summary.requests} recorded requests"]
    for found in summary.paths.values():
        rows.extend(_path_text(found))
    rows.append("")
    rows.append(
        f"calls to the Claude stream in this file: {summary.usage.calls}, "
        f"and the limit of one run is {CLAUDE_CALL_LIMIT}"
    )
    rows.append(
        f"token usage of the file: {_usage_text(summary.usage)}, at "
        f"US${INPUT_USD_PER_MILLION:.2f} and US${OUTPUT_USD_PER_MILLION:.2f} "
        "for each million tokens"
    )
    return "\n".join(rows) + "\n"
