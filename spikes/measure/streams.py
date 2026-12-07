"""The stream measurement of the M0-4 spike. Throwaway code.

The second command of the measurement script. One command runs the whole
measurement: the wake of path 1, the timed streams, the calls to the Claude
stream, the series on path 2 and the summary. The script writes one line
for each request. It needs no secret, and it holds no key.

High-risk code (Money): a call to the Claude stream costs real API spend.
`planned_claude_calls`, `refuse_over_the_limit` and `CallBudget` are the
guard of that spend, with the fixed value `CLAUDE_CALL_LIMIT` of
`record.py`. The owner reads them before the merge.

    python streams.py --path1 <address> --path2 <address>
    python streams.py --summary <results file>
"""

import argparse
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from measure import RESULTS_DIR, Results, is_usable, keep_awake, now
from record import (
    CLAUDE,
    CLAUDE_CALL_LIMIT,
    PATH_1,
    PATH_2,
    SERIES,
    TIMED,
    TIMED_GZIP,
    WAKE,
)
from stream_probe import CLAUDE_ROUTE, TIMED_ROUTE, ask_stream, ask_wake
from stream_summary import is_stream_file, render_streams, summarize_streams
from summary import read_lines

# The route of each step, and whether the step asks for gzip.
ROUTES = {
    TIMED: (TIMED_ROUTE, False),
    TIMED_GZIP: (TIMED_ROUTE, True),
    CLAUDE: (CLAUDE_ROUTE, False),
    SERIES: (CLAUDE_ROUTE, False),
}


@dataclass(frozen=True)
class StreamSettings:
    """The settings of one stream measurement. The defaults are those of the spec."""

    path_1: str | None = None
    path_2: str | None = None
    # The timed streams to each path, without and with gzip asked.
    timed_runs: int = 10
    gzip_runs: int = 10
    # The calls to the Claude stream on each path, and the series on path 2.
    claude_calls: int = 20
    series_calls: int = 100
    # The seconds from the start of one call to the start of the next.
    claude_every_s: float = 5.0
    series_every_s: float = 2.0
    # The time that the wake of path 1 has for the hello answer.
    wake_budget_s: float = 180.0
    # The time that one stream request has. No step of the spec sets it. A
    # timed stream takes 5 seconds, and the answer of the model is short.
    stream_budget_s: float = 60.0


STREAM_DEFAULTS = StreamSettings()


class OverTheCallLimit(Exception):
    """The run would send more calls to the Claude stream than the limit."""


def _targets(settings: StreamSettings) -> list[tuple[str, str]]:
    return [
        (path, address)
        for path, address in ((PATH_1, settings.path_1), (PATH_2, settings.path_2))
        if address is not None
    ]


def planned_claude_calls(settings: StreamSettings) -> int:
    """Give the number of calls to the Claude stream that a run would send."""
    on_each_path = settings.claude_calls * len(_targets(settings))
    series = settings.series_calls if settings.path_2 is not None else 0
    return on_each_path + series


def refuse_over_the_limit(settings: StreamSettings) -> None:
    """Refuse a run that would send more calls than the limit."""
    counts = (
        settings.timed_runs,
        settings.gzip_runs,
        settings.claude_calls,
        settings.series_calls,
    )
    if min(counts) < 0:
        raise ValueError("a count of the run is under 0")
    planned = planned_claude_calls(settings)
    if planned > CLAUDE_CALL_LIMIT:
        raise OverTheCallLimit(
            f"the run would send {planned} calls to the Claude stream, "
            f"and the limit of one run is {CLAUDE_CALL_LIMIT}"
        )


class CallBudget:
    """The count of the calls to the Claude stream that a run has sent.

    It is the second guard, behind the check of the plan. Every request to
    the Claude stream takes one call here first, so the run cannot send
    call 141 whatever its steps do.
    """

    def __init__(self) -> None:
        self.sent = 0

    def take(self) -> None:
        if self.sent >= CLAUDE_CALL_LIMIT:
            raise OverTheCallLimit(
                f"the run has sent {self.sent} calls to the Claude stream, "
                f"and the limit of one run is {CLAUDE_CALL_LIMIT}"
            )
        self.sent += 1


class _Run:
    """One run: its settings, its results file and its count of calls."""

    def __init__(
        self, settings: StreamSettings, results: Results, say: Callable[[str], None]
    ) -> None:
        self.settings = settings
        self.results = results
        self.say = say
        self.budget = CallBudget()

    def wake(self, address: str) -> bool:
        """Send one `GET /hello` to path 1. Say whether the hello answer came."""
        self.say(
            f"the wake of {PATH_1}: one GET /hello, "
            f"with up to {self.settings.wake_budget_s:g} seconds"
        )
        requested_at = now()
        record = ask_wake(address, self.settings.wake_budget_s)
        self.results.write(
            {"time": requested_at, "step": WAKE, "path": PATH_1, "request": 1, **record}
        )
        return record["hello"]

    def send(self, step: str, path: str, address: str, request: int) -> None:
        """Send one request of a step and write its line.

        This is the only place of the run that asks a stream route. A
        request to the Claude stream takes one call of the budget first.
        """
        route, gzip = ROUTES[step]
        if route == CLAUDE_ROUTE:
            self.budget.take()
        requested_at = now()
        record = ask_stream(address, route, gzip, self.settings.stream_budget_s)
        self.results.write(
            {
                "time": requested_at,
                "step": step,
                "path": path,
                "request": request,
                **record,
            }
        )

    def step(
        self, step: str, path: str, address: str, count: int, every_s: float = 0.0
    ) -> None:
        """Send the requests of one step to one path, one after the other.

        `every_s` counts from the start of one request to the start of the
        next. A request that takes longer gets the next request at once.
        Each request ends before the next starts, so no two are open at the
        same time.
        """
        if count:
            self.say(f"{step}: {count} requests to {path}")
        for request in range(1, count + 1):
            asked_at = time.monotonic()
            self.send(step, path, address, request)
            wait_s = asked_at + every_s - time.monotonic()
            if request < count and wait_s > 0:
                time.sleep(wait_s)


def measure_streams(
    settings: StreamSettings, results_file: Path, say: Callable[[str], None] = print
) -> bool:
    """Run the steps of the spec in its order. Write one line for each request.

    It refuses a run over the call limit before it makes the results file
    and before the first request. It gives `False` when the wake of path 1
    gave no hello answer: the run then stops, with no request to a stream.
    """
    refuse_over_the_limit(settings)
    targets = _targets(settings)
    results = Results(results_file)
    run = _Run(settings, results, say)
    try:
        if settings.path_1 is not None and not run.wake(settings.path_1):
            say(f"{PATH_1} gave no hello answer, so the run stops here")
            return False
        for step, count in (
            (TIMED, settings.timed_runs),
            (TIMED_GZIP, settings.gzip_runs),
        ):
            for path, address in targets:
                run.step(step, path, address, count)
        for path, address in targets:
            run.step(
                CLAUDE, path, address, settings.claude_calls, settings.claude_every_s
            )
        if settings.path_2 is not None:
            run.step(
                SERIES,
                PATH_2,
                settings.path_2,
                settings.series_calls,
                settings.series_every_s,
            )
        say(f"{run.budget.sent} calls to the Claude stream in this run")
    finally:
        results.close()
    return True


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Measure the stream routes of both paths of the M0-4 spike.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        # A short form of an option could hide what a command asks for.
        allow_abbrev=False,
    )
    parser.add_argument(
        "--path1",
        metavar="ADDRESS",
        help="the address of path 1: the pass-through Worker, or a local hello service",
    )
    parser.add_argument(
        "--path2", metavar="ADDRESS", help="the address of path 2: the Python Worker"
    )
    parser.add_argument(
        "--timed",
        type=int,
        default=STREAM_DEFAULTS.timed_runs,
        help="the number of timed streams to each path",
    )
    parser.add_argument(
        "--gzip",
        type=int,
        default=STREAM_DEFAULTS.gzip_runs,
        help="the number of timed streams with gzip asked, to each path",
    )
    parser.add_argument(
        "--claude",
        type=int,
        help="the number of calls to the Claude stream on each path "
        f"(default: {STREAM_DEFAULTS.claude_calls})",
    )
    parser.add_argument(
        "--series",
        type=int,
        help="the number of calls to the Claude stream in the series on path 2 "
        f"(default: {STREAM_DEFAULTS.series_calls})",
    )
    parser.add_argument(
        "--no-claude",
        action="store_true",
        help="leave out the Claude stream: the run then makes no call to it",
    )
    parser.add_argument(
        "--results",
        type=Path,
        metavar="FILE",
        help="the new results file (default: a file in results/, named by the time)",
    )
    parser.add_argument(
        "--summary",
        type=Path,
        metavar="FILE",
        help="make the summary again from this results file, with no request",
    )
    return parser


def _settings(arguments: argparse.Namespace) -> StreamSettings:
    """The settings that the arguments ask for.

    An argument sets a path or a count. No argument sets the pace of the
    calls, the time of the wake or the call limit.
    """
    claude_calls, series_calls = arguments.claude, arguments.series
    if arguments.no_claude:
        claude_calls, series_calls = 0, 0
    if claude_calls is None:
        claude_calls = STREAM_DEFAULTS.claude_calls
    if series_calls is None:
        series_calls = STREAM_DEFAULTS.series_calls
    return StreamSettings(
        path_1=arguments.path1,
        path_2=arguments.path2,
        timed_runs=arguments.timed,
        gzip_runs=arguments.gzip,
        claude_calls=claude_calls,
        series_calls=series_calls,
    )


def _parse(argv: list[str] | None) -> tuple[argparse.Namespace, StreamSettings | None]:
    """Read the arguments. Give no settings when the command asks for a summary."""
    parser = _parser()
    arguments = parser.parse_args(argv)
    if arguments.summary is not None:
        return arguments, None
    if arguments.path1 is None and arguments.path2 is None:
        parser.error("give --path1, --path2 or both, or give --summary")
    for name in ("path1", "path2"):
        address = getattr(arguments, name)
        if address is not None and not is_usable(address):
            parser.error(f"--{name} must be an http or https address")
    for name in ("timed", "gzip", "claude", "series"):
        count = getattr(arguments, name)
        if count is not None and count < 0:
            parser.error(f"--{name} must be 0 or more")
    if arguments.no_claude and (
        arguments.claude is not None or arguments.series is not None
    ):
        parser.error("--no-claude goes with no --claude and with no --series")
    settings = _settings(arguments)
    try:
        # The guard of the spend, before the results file and before the
        # first request. `measure_streams` checks the same plan again.
        refuse_over_the_limit(settings)
    except OverTheCallLimit as refusal:
        parser.error(str(refusal))
    if arguments.results is None:
        started = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        arguments.results = RESULTS_DIR / f"streams-{started}.jsonl"
    if arguments.results.exists():
        parser.error(f"the results file {arguments.results} exists already")
    return arguments, settings


def settings_from(argv: list[str]) -> tuple[StreamSettings, Path]:
    """Give the settings and the results file that the arguments ask for."""
    arguments, settings = _parse(argv)
    assert settings is not None
    return settings, arguments.results


def main(argv: list[str] | None = None) -> int:
    arguments, settings = _parse(argv)

    def say(text: str) -> None:
        print(text, flush=True)

    whole_run = True
    results_file = arguments.summary
    if settings is not None:
        results_file = arguments.results
        results_file.parent.mkdir(parents=True, exist_ok=True)
        say(f"results file: {results_file}")
        say(
            f"calls to the Claude stream in this run: {planned_claude_calls(settings)} "
            f"at most, and the limit of one run is {CLAUDE_CALL_LIMIT}"
        )
        with keep_awake(say):
            whole_run = measure_streams(settings, results_file, say)
        say("")
    lines = read_lines(results_file)
    if not is_stream_file(lines):
        _parser().error(f"{results_file} is no results file of the stream measurement")
    print(render_streams(summarize_streams(lines)), end="")
    return 0 if whole_run else 1


if __name__ == "__main__":
    raise SystemExit(main())
