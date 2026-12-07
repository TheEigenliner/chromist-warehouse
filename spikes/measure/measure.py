"""The measurement script of the M0-3 spike. Throwaway code.

One command runs the whole measurement: the attempts after a long idle
time, the warm burst and the summary. The script writes one line for each
request. It needs no secret.

    python measure.py --path1 <address> --path2 <address>
    python measure.py --summary <results file>
"""

import argparse
import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from probe import ask
from record import AFTER_IDLE, BURST, PATH_1, PATH_2
from summary import (
    WANTED_RUNS,
    is_valid_cold_run,
    read_lines,
    render,
    summarize,
)

RESULTS_DIR = Path(__file__).resolve().parent / "results"


@dataclass(frozen=True)
class Settings:
    """The settings of one measurement. The defaults are those of the spec."""

    path_1: str | None = None
    path_2: str | None = None
    idle_s: float = 20 * 60
    wanted_runs: int = WANTED_RUNS
    max_attempts: int = 15
    burst: int = 20
    retry_every_s: float = 2.0
    run_budget_s: float = 180.0


DEFAULTS = Settings()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class _Results:
    """The results file. Each line is on the disk before the next request."""

    def __init__(self, results_file: Path) -> None:
        # Mode "x": the script never writes over the results of another run.
        self._file = results_file.open("x")

    def write(self, line: dict) -> None:
        self._file.write(json.dumps(line) + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()


def _ask_and_record(
    results: _Results,
    path: str,
    address: str,
    position: dict,
    before_ms: float,
    timeout_s: float,
) -> dict:
    """Send one request and write its line. Give the line.

    `before_ms` is the time of the run before this request. So `hello_ms`
    counts from the first request of the run until the whole hello answer.
    """
    requested_at = _now()
    record = ask(address, path, timeout_s)
    hello_ms = round(before_ms + record["request_ms"], 1) if record["hello"] else None
    line = {"time": requested_at, **position, "path": path, **record}
    line["hello_ms"] = hello_ms
    results.write(line)
    return line


def _run_after_idle(
    results: _Results, settings: Settings, attempt: int, path: str, address: str
) -> list[dict]:
    """Make the run of one attempt on one path. Give its recorded lines.

    When a response is not a hello answer, the script asks again after the
    interval, until the hello answer or the end of the time of the run.
    """
    lines: list[dict] = []
    run_started = time.monotonic()
    deadline = run_started + settings.run_budget_s
    while True:
        position = {"phase": AFTER_IDLE, "attempt": attempt, "request": len(lines) + 1}
        asked_at = time.monotonic()
        before_ms = (asked_at - run_started) * 1000 if lines else 0.0
        line = _ask_and_record(
            results, path, address, position, before_ms, deadline - asked_at
        )
        lines.append(line)
        if line["hello"]:
            return lines
        # The interval counts from request to request. A response that took
        # longer than the interval gets the next request at once.
        next_at = max(asked_at + settings.retry_every_s, time.monotonic())
        if next_at >= deadline:
            return lines
        time.sleep(next_at - time.monotonic())


def _burst(results: _Results, settings: Settings, path: str, address: str) -> None:
    """Send the warm burst to one path: requests in a row, each one recorded.

    A request of the burst is its own run, and the script does not ask again.
    """
    for request in range(1, settings.burst + 1):
        position = {"phase": BURST, "attempt": None, "request": request}
        _ask_and_record(results, path, address, position, 0.0, settings.run_budget_s)


def measure(
    settings: Settings, results_file: Path, say: Callable[[str], None] = print
) -> None:
    """Run the attempts and the burst. Write one line for each request."""
    targets = [
        (path, address)
        for path, address in ((PATH_1, settings.path_1), (PATH_2, settings.path_2))
        if address is not None
    ]
    results = _Results(results_file)
    try:
        valid_cold_runs = 0
        for attempt in range(1, settings.max_attempts + 1):
            say(
                f"attempt {attempt} of at most {settings.max_attempts}: "
                f"idle for {settings.idle_s:g} seconds"
            )
            time.sleep(settings.idle_s)
            for path, address in targets:
                requests = _run_after_idle(results, settings, attempt, path, address)
                if path == PATH_1 and is_valid_cold_run(requests):
                    valid_cold_runs += 1
            say(f"attempt {attempt}: {valid_cold_runs} valid cold runs on path 1")
            if valid_cold_runs >= settings.wanted_runs:
                break
        for path, address in targets:
            say(f"burst of {settings.burst} requests to {path}")
            _burst(results, settings, path, address)
    finally:
        results.close()


@contextmanager
def keep_awake(say: Callable[[str], None]) -> Iterator[None]:
    """Keep the laptop awake until the script ends.

    `caffeinate` is a tool of macOS. `-i` stops the idle sleep, and `-s`
    stops the system sleep on mains power. `-w` ends the tool when this
    process ends, also when this process is killed. A closed lid still
    sends the laptop to sleep.
    """
    caffeinate = shutil.which("caffeinate")
    if caffeinate is None:
        say("warning: no `caffeinate` here, so nothing keeps this system awake")
        yield
        return
    keeper = subprocess.Popen([caffeinate, "-i", "-s", "-w", str(os.getpid())])
    try:
        yield
    finally:
        keeper.terminate()
        keeper.wait()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Measure the wake time of the hello services of the M0-3 spike.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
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
        "--idle-minutes",
        type=float,
        default=DEFAULTS.idle_s / 60,
        help="the idle time before each attempt, in minutes",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULTS.wanted_runs,
        help="the number of valid cold runs on path 1 that ends the attempts",
    )
    parser.add_argument(
        "--max-attempts",
        type=int,
        default=DEFAULTS.max_attempts,
        help="the highest number of attempts",
    )
    parser.add_argument(
        "--burst",
        type=int,
        default=DEFAULTS.burst,
        help="the number of requests in the warm burst to each path",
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


def _is_usable(address: str) -> bool:
    """Say whether an address is one that the script can ask.

    A bad address must not wait until the first request, which comes after
    the first idle time. Reading the port checks it.
    """
    try:
        parts = urlsplit(address)
        return (
            parts.scheme in ("http", "https")
            and bool(parts.hostname)
            and parts.port != 0
        )
    except ValueError:
        return False


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = _parser()
    arguments = parser.parse_args(argv)
    if arguments.runs < 1:
        parser.error("--runs must be 1 or more")
    if arguments.summary is not None:
        return arguments
    if arguments.path1 is None and arguments.path2 is None:
        parser.error("give --path1, --path2 or both, or give --summary")
    for name in ("path1", "path2"):
        address = getattr(arguments, name)
        if address is None:
            continue
        usable = _is_usable(address)
        if not usable:
            parser.error(f"--{name} must be an http or https address")
    if arguments.idle_minutes < 0:
        parser.error("--idle-minutes must be 0 or more")
    if arguments.max_attempts < 1:
        parser.error("--max-attempts must be 1 or more")
    if arguments.burst < 0:
        parser.error("--burst must be 0 or more")
    if arguments.results is None:
        started = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        arguments.results = RESULTS_DIR / f"run-{started}.jsonl"
    if arguments.results.exists():
        parser.error(f"the results file {arguments.results} exists already")
    return arguments


def _settings(arguments: argparse.Namespace) -> Settings:
    return Settings(
        path_1=arguments.path1,
        path_2=arguments.path2,
        idle_s=arguments.idle_minutes * 60,
        wanted_runs=arguments.runs,
        max_attempts=arguments.max_attempts,
        burst=arguments.burst,
    )


def settings_from(argv: list[str]) -> tuple[Settings, Path]:
    """Give the settings and the results file that the arguments ask for."""
    arguments = _parse(argv)
    return _settings(arguments), arguments.results


def main(argv: list[str] | None = None) -> int:
    arguments = _parse(argv)

    def say(text: str) -> None:
        print(text, flush=True)

    results_file = arguments.summary
    if results_file is None:
        results_file = arguments.results
        results_file.parent.mkdir(parents=True, exist_ok=True)
        say(f"results file: {results_file}")
        with keep_awake(say):
            measure(_settings(arguments), results_file, say)
        say("")
    print(render(summarize(read_lines(results_file), arguments.runs)), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
