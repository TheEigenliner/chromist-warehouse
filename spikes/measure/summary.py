"""The summary of a results file. It makes no request.

It reads the recorded lines, sorts them into runs and judges each run and
each check that the script can judge. The limits are those of section 6 of
the M0-3 spec. The script judges no card request and no dashboard figure.
"""

import json
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from record import AFTER_IDLE, BURST, ERROR_1102, PATH_1, PATH_2

PATH_TITLES = {
    PATH_1: "path 1, Render behind the pass-through Worker",
    PATH_2: "path 2, the Python Worker",
}

# The limits of the spec, section 6. They were set before the run.
WAKE_LIMIT_MS = 60_000
RSS_LIMIT_BYTES = 268_435_456
PATH_2_LIMIT_MS = 3_000
WANTED_RUNS = 10

# The libraries that each path must report as `ok`.
PLANNED_LIBRARIES = {
    PATH_1: ("fastapi", "anthropic", "psycopg"),
    PATH_2: ("fastapi", "anthropic"),
}

PASS = "pass"
FAIL = "fail"
NOT_VALID = "not valid"
NO_RESULT = "no result"

# The names of the checks of section 6 that the script can judge. A run
# that breaks a check holds the name of that check among its reasons.
IMPORTS = "the imports"
NUMBER_OF_RUNS = "the number of runs"
WAKE_TIME = "the wake time"
WORKER_CAN_WAIT = "the Worker can wait"
RAM = "RAM"
AFTER_IDLE_REQUEST = "the first request after idle"
CPU_LIMIT = "the CPU limit"


@dataclass
class Run:
    """The requests of one attempt on one path, and what they show."""

    path: str
    attempt: int
    verdict: str
    reasons: list[str] = field(default_factory=list)
    requests: int = 1
    first_response: str = ""
    hello_ms: float | None = None
    x_upstream_ms: float | None = None
    rss_bytes: int | None = None
    new_instance: bool = False


@dataclass
class Times:
    """The number of runs and their times until the whole hello answer."""

    count: int = 0
    median_ms: float | None = None
    fastest_ms: float | None = None
    slowest_ms: float | None = None


@dataclass
class Check:
    name: str
    verdict: str
    detail: str = ""


@dataclass
class PathSummary:
    path: str
    runs: list[Run] = field(default_factory=list)
    cold: Times = field(default_factory=Times)
    burst: Times = field(default_factory=Times)
    burst_requests: int = 0
    requests: int = 0
    # The number of responses that are no hello answer, by their kind.
    not_hello: dict[str, int] = field(default_factory=dict)
    rss_after_burst: int | None = None
    new_instances: int = 0
    checks: list[Check] = field(default_factory=list)


@dataclass
class Summary:
    requests: int = 0
    paths: dict[str, PathSummary] = field(default_factory=dict)


def read_lines(results_file: Path) -> list[dict]:
    """Read the recorded lines of a results file."""
    with results_file.open() as lines:
        return [json.loads(row) for row in lines if row.strip()]


def hello_line(requests: list[dict]) -> dict | None:
    """Give the first hello answer among the requests of one run."""
    return next((row for row in requests if row["hello"]), None)


def is_valid_cold_run(requests: list[dict]) -> bool:
    """Say whether the requests of one run prove that the instance was asleep.

    The hello answer must be the first of its instance, and the instance
    must be younger than the time that the run took.
    """
    answer = hello_line(requests)
    if answer is None:
        return False
    return (
        answer["request_count"] == 1 and answer["uptime_s"] < answer["hello_ms"] / 1000
    )


def _first_response_text(first: dict) -> str:
    status = "no status" if first["status"] is None else f"HTTP {first['status']}"
    return f"{first['kind']}, {status}"


def _run_of(path: str, attempt: int, requests: list[dict]) -> Run:
    """Collect the figures of one run. The verdict comes after."""
    run = Run(
        path,
        attempt,
        NOT_VALID,
        requests=len(requests),
        first_response=_first_response_text(requests[0]),
    )
    answer = hello_line(requests)
    if answer is not None:
        run.hello_ms = answer["hello_ms"]
        run.x_upstream_ms = answer["x_upstream_ms"]
        run.rss_bytes = answer["rss_bytes"]
        run.new_instance = answer["request_count"] == 1
    return run


def _why_not_valid(requests: list[dict]) -> str:
    """Name a run of path 1 that has a hello answer and is no valid cold run."""
    answer = hello_line(requests)
    assert answer is not None
    if answer["uptime_s"] < answer["hello_ms"] / 1000:
        # The instance is younger than the run, and this answer is not its
        # first. An earlier request of the run woke it, and that answer did
        # not arrive. The spec counts the run as not valid.
        return f"woke in this run with request_count {answer['request_count']}"
    return "warm"


def _judge_path_1(attempt: int, requests: list[dict]) -> Run:
    run = _run_of(PATH_1, attempt, requests)
    if run.hello_ms is None:
        run.reasons = ["no hello answer"]
        return run
    if not is_valid_cold_run(requests):
        run.reasons = [_why_not_valid(requests)]
        return run
    first = requests[0]
    if run.hello_ms > WAKE_LIMIT_MS:
        run.reasons.append(WAKE_TIME)
    if not (first["hello"] and first["status"] == 200):
        run.reasons.append(WORKER_CAN_WAIT)
    if run.rss_bytes is None or run.rss_bytes > RSS_LIMIT_BYTES:
        run.reasons.append(RAM)
    run.verdict = FAIL if run.reasons else PASS
    return run


def _judge_path_2(attempt: int, requests: list[dict]) -> Run:
    # A run on path 2 counts with a new instance and with an old one.
    run = _run_of(PATH_2, attempt, requests)
    if run.hello_ms is None:
        run.verdict, run.reasons = FAIL, ["no hello answer"]
    elif run.hello_ms > PATH_2_LIMIT_MS:
        run.verdict, run.reasons = FAIL, [AFTER_IDLE_REQUEST]
    else:
        run.verdict = PASS
    return run


def _requests_by_attempt(lines: list[dict]) -> dict[int, list[dict]]:
    """Sort the after-idle lines of one path into runs, by attempt."""
    runs: dict[int, list[dict]] = {}
    for row in lines:
        if row["phase"] == AFTER_IDLE:
            runs.setdefault(row["attempt"], []).append(row)
    for requests in runs.values():
        requests.sort(key=lambda row: row["request"])
    return dict(sorted(runs.items()))


def _times(values: list[float]) -> Times:
    if not values:
        return Times()
    return Times(len(values), statistics.median(values), min(values), max(values))


def _check_imports(path: str, lines: list[dict]) -> Check:
    name = IMPORTS
    answers = [row["imports"] for row in lines if row["hello"]]
    if not answers:
        return Check(name, NO_RESULT, "no hello answer")
    wanted = {library: "ok" for library in PLANNED_LIBRARIES[path]}
    for imports in answers:
        if imports != wanted:
            return Check(name, FAIL, json.dumps(imports, sort_keys=True))
    return Check(name, PASS, ", ".join(wanted) + ": ok")


def _check_valid_runs(
    name: str, limit: str, valid: list[Run], wanted_runs: int
) -> Check:
    """Judge one check that holds in every valid cold run.

    One run that breaks the limit is a fail. A pass needs the wanted number
    of valid cold runs.
    """
    failed = [run.attempt for run in valid if name in run.reasons]
    if failed:
        verdict, detail = FAIL, "failed in run " + ", ".join(map(str, failed))
    elif len(valid) < wanted_runs:
        verdict, detail = NO_RESULT, f"{len(valid)} valid cold runs are too few"
    else:
        verdict, detail = PASS, ""
    return Check(name, verdict, ", ".join(text for text in (limit, detail) if text))


def _summarize_path_1(lines: list[dict], wanted_runs: int) -> PathSummary:
    runs = [
        _judge_path_1(attempt, requests)
        for attempt, requests in _requests_by_attempt(lines).items()
    ]
    valid = [run for run in runs if run.verdict != NOT_VALID]
    count = f"{len(valid)} valid cold runs in {len(runs)} attempts"
    if len(valid) >= wanted_runs:
        number_of_runs = Check(NUMBER_OF_RUNS, PASS, count)
    else:
        number_of_runs = Check(
            NUMBER_OF_RUNS, FAIL, f"{count}, and the spec wants {wanted_runs}"
        )
    checks = [
        _check_imports(PATH_1, lines),
        number_of_runs,
        _check_valid_runs(WAKE_TIME, "60 seconds at most", valid, wanted_runs),
        _check_valid_runs(WORKER_CAN_WAIT, "", valid, wanted_runs),
        _check_valid_runs(RAM, "268,435,456 bytes at most", valid, wanted_runs),
    ]
    cold = _times([run.hello_ms for run in valid if run.hello_ms is not None])
    return PathSummary(PATH_1, runs, cold, checks=checks)


def _summarize_path_2(lines: list[dict]) -> PathSummary:
    runs = [
        _judge_path_2(attempt, requests)
        for attempt, requests in _requests_by_attempt(lines).items()
    ]
    name, limit = AFTER_IDLE_REQUEST, "3 seconds at most"
    failed = [run.attempt for run in runs if run.verdict == FAIL]
    if not runs:
        after_idle = Check(name, NO_RESULT, f"{limit}, no attempt")
    elif failed:
        after_idle = Check(
            name, FAIL, f"{limit}, failed in run " + ", ".join(map(str, failed))
        )
    else:
        after_idle = Check(name, PASS, limit)
    errors_1102 = sum(1 for row in lines if row["cf_error"] == ERROR_1102)
    if errors_1102:
        cpu = Check(CPU_LIMIT, FAIL, f"{errors_1102} requests got Error 1102")
        # Cloudflare gives Error 1102 for the CPU limit and for the memory
        # limit. The response does not say which of the two it was.
        ram = Check(
            RAM,
            NO_RESULT,
            "Error 1102 is also the error of the memory limit, "
            "and the dashboard of Cloudflare shows which limit it was",
        )
    else:
        cpu = Check(CPU_LIMIT, PASS, "no Error 1102")
        ram = Check(RAM, PASS, "no Error 1102, which is the error of this limit")
    checks = [_check_imports(PATH_2, lines), after_idle, cpu, ram]
    cold = _times([run.hello_ms for run in runs if run.hello_ms is not None])
    return PathSummary(
        PATH_2,
        runs,
        cold,
        new_instances=sum(1 for run in runs if run.new_instance),
        checks=checks,
    )


def summarize(lines: list[dict], wanted_runs: int = WANTED_RUNS) -> Summary:
    """Judge the recorded lines. A path with no line gets no summary."""
    summary = Summary(requests=len(lines))
    for path in (PATH_1, PATH_2):
        of_path = [row for row in lines if row["path"] == path]
        if not of_path:
            continue
        if path == PATH_1:
            path_summary = _summarize_path_1(of_path, wanted_runs)
        else:
            path_summary = _summarize_path_2(of_path)
        burst = [row for row in of_path if row["phase"] == BURST]
        answers = [row for row in burst if row["hello"]]
        path_summary.burst = _times([row["hello_ms"] for row in answers])
        path_summary.burst_requests = len(burst)
        path_summary.requests = len(of_path)
        for row in of_path:
            if not row["hello"]:
                kind = row["kind"]
                path_summary.not_hello[kind] = path_summary.not_hello.get(kind, 0) + 1
        if answers:
            last = max(answers, key=lambda row: row["request"])
            path_summary.rss_after_burst = last["rss_bytes"]
        summary.paths[path] = path_summary
    return summary


def _ms(value: float) -> str:
    return f"{value:.1f} ms"


def _run_text(run: Run) -> str:
    if run.verdict == NOT_VALID:
        verdict = f"{run.reasons[0]}, {NOT_VALID}"
    elif run.reasons:
        verdict = f"{run.verdict} ({', '.join(run.reasons)})"
    else:
        verdict = run.verdict
    figures = [f"first response {run.first_response}"]
    if run.hello_ms is not None:
        figures.append(f"hello answer after {_ms(run.hello_ms)}")
    if run.requests > 1:
        figures.append(f"{run.requests} requests")
    if run.path == PATH_1:
        if run.x_upstream_ms is not None:
            figures.append(f"x-upstream-ms {run.x_upstream_ms}")
        if run.hello_ms is not None:
            figures.append(f"rss_bytes {run.rss_bytes}")
    elif run.hello_ms is not None:
        figures.append("new instance" if run.new_instance else "old instance")
    return f"  run {run.attempt}: {verdict}. " + ", ".join(figures)


def _times_text(times: Times) -> str:
    assert times.median_ms is not None
    assert times.fastest_ms is not None and times.slowest_ms is not None
    return (
        f"{times.count} runs, median {_ms(times.median_ms)}, "
        f"fastest {_ms(times.fastest_ms)}, slowest {_ms(times.slowest_ms)}"
    )


def _path_text(path_summary: PathSummary) -> list[str]:
    rows = ["", PATH_TITLES[path_summary.path]]
    rows.extend(_run_text(run) for run in path_summary.runs)
    # Path 1 counts its valid cold runs. Path 2 counts every run after the
    # idle time, because an idle time does not force a new instance there.
    if path_summary.path == PATH_1:
        if path_summary.cold.count:
            rows.append(f"  cold runs: {_times_text(path_summary.cold)}")
        else:
            rows.append("  cold runs: 0 valid cold runs, so no wake time")
    elif path_summary.cold.count:
        rows.append(f"  runs after the idle time: {_times_text(path_summary.cold)}")
    else:
        rows.append("  runs after the idle time: 0 runs with a hello answer")
    if path_summary.path == PATH_2:
        rows.append(
            f"  new instance in {path_summary.new_instances} "
            f"of {len(path_summary.runs)} attempts"
        )
    if path_summary.burst.count:
        rows.append(
            f"  burst: {_times_text(path_summary.burst)}, "
            f"from {path_summary.burst_requests} requests"
        )
    else:
        rows.append(
            f"  burst: 0 hello answers from {path_summary.burst_requests} requests"
        )
    if path_summary.path == PATH_1:
        rows.append(f"  rss_bytes after the burst: {path_summary.rss_after_burst}")
    kinds = ", ".join(
        f"{kind} {count}" for kind, count in sorted(path_summary.not_hello.items())
    )
    rows.append(
        f"  not a hello answer: {sum(path_summary.not_hello.values())} "
        f"of {path_summary.requests} requests" + (f" ({kinds})" if kinds else "")
    )
    rows.append("  checks:")
    for check in path_summary.checks:
        detail = f" ({check.detail})" if check.detail else ""
        rows.append(f"    {check.name}: {check.verdict}{detail}")
    return rows


def render(summary: Summary) -> str:
    """Give the summary as text for the terminal."""
    rows = [f"Summary of {summary.requests} recorded requests"]
    for path_summary in summary.paths.values():
        rows.extend(_path_text(path_summary))
    return "\n".join(rows) + "\n"
