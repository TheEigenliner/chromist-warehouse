"""Checks of the stream command: its arguments, its results file, its summary."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from recorded import FOUR_RUNS
from stream_recorded import claude_line, numbered, timed_line
from stream_stubs import Asked, path_stub, unit
from stubs import json_reply

from streams import main, settings_from

SCRIPT = Path(__file__).resolve().parent.parent / "streams.py"
BOTH = ["--path1", "https://one.example", "--path2", "https://two.example"]


def test_the_defaults_of_the_command_are_those_of_the_spec() -> None:
    settings, _ = settings_from(BOTH)

    assert settings.path_1 == "https://one.example"
    assert settings.path_2 == "https://two.example"
    assert (settings.timed_runs, settings.gzip_runs) == (10, 10)
    assert (settings.claude_calls, settings.series_calls) == (20, 100)
    assert (settings.claude_every_s, settings.series_every_s) == (5, 2)
    assert settings.wake_budget_s == 180


def test_the_arguments_can_lower_each_count() -> None:
    settings, results = settings_from(
        ["--path2", "http://127.0.0.1:8787", "--timed", "3", "--gzip", "2"]
        + ["--claude", "4", "--series", "5", "--results", "somewhere/file.jsonl"]
    )

    assert settings.path_1 is None
    assert settings.path_2 == "http://127.0.0.1:8787"
    assert (settings.timed_runs, settings.gzip_runs) == (3, 2)
    assert (settings.claude_calls, settings.series_calls) == (4, 5)
    # No argument changes the pace of the calls or the time of the wake.
    assert (settings.claude_every_s, settings.series_every_s) == (5, 2)
    assert settings.wake_budget_s == 180
    assert results == Path("somewhere/file.jsonl")


def test_one_argument_leaves_out_the_claude_stream() -> None:
    settings, _ = settings_from(BOTH + ["--no-claude"])

    assert (settings.claude_calls, settings.series_calls) == (0, 0)
    assert (settings.timed_runs, settings.gzip_runs) == (10, 10)


def test_the_default_results_file_is_beside_the_script_and_named_by_the_time() -> None:
    _, results = settings_from(BOTH)

    assert results.parent == SCRIPT.parent / "results"
    assert re.fullmatch(r"streams-\d{8}T\d{6}Z\.jsonl", results.name)


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--path1", "one.example"],
        ["--path2", "ftp://two.example"],
        BOTH + ["--timed", "-1"],
        BOTH + ["--gzip", "-1"],
        BOTH + ["--claude", "-1"],
        BOTH + ["--series", "-1"],
        BOTH + ["--no-claude", "--claude", "5"],
        BOTH + ["--no-claude", "--series", "5"],
    ],
)
def test_the_command_refuses_arguments_that_it_cannot_use(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(arguments)

    assert stopped.value.code == 2
    assert "error" in capsys.readouterr().err


# The guard of the spend: one run sends 140 calls to the Claude stream at most.


@pytest.mark.parametrize(
    "counts",
    [
        ["--claude", "21"],
        ["--series", "101"],
        ["--claude", "71", "--series", "0"],
        ["--claude", "0", "--series", "141"],
        ["--claude", "1000000"],
    ],
)
def test_the_command_refuses_more_than_140_calls_and_sends_no_request(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], counts: list[str]
) -> None:
    results = tmp_path / "new-folder" / "results.jsonl"

    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        arguments = ["--path1", path_1.address, "--path2", path_2.address]
        with pytest.raises(SystemExit) as stopped:
            main(arguments + counts + ["--results", str(results)])
        time.sleep(0.05)
        asked = path_1.requests + path_2.requests

    assert stopped.value.code == 2
    assert asked == []
    assert not results.parent.exists()
    error = capsys.readouterr().err
    assert "the limit of one run is 140" in error


@pytest.mark.parametrize(
    "arguments",
    [
        BOTH,
        BOTH + ["--claude", "70", "--series", "0"],
        ["--path2", "https://two.example", "--claude", "40"],
        ["--path2", "https://two.example", "--claude", "0", "--series", "140"],
        # Path 1 has no series, so its count does not add to the plan.
        ["--path1", "https://one.example", "--claude", "140", "--series", "999"],
    ],
)
def test_the_command_takes_a_plan_of_140_calls_or_fewer(arguments: list[str]) -> None:
    settings_from(arguments)


@pytest.mark.parametrize(
    "option", ["--limit", "--call-limit", "--max-calls", "--claude-limit", "--force"]
)
def test_no_argument_raises_the_call_limit(
    option: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(BOTH + ["--claude", "21", option, "300"])

    assert stopped.value.code == 2
    # The command does not know the option, so it never reads the counts.
    assert "unrecognized arguments" in capsys.readouterr().err


def _run_arguments(path_1: str, path_2: str, results: Path) -> list[str]:
    return ["--path1", path_1, "--path2", path_2, "--timed", "1", "--gzip", "1"] + [
        "--claude",
        "1",
        "--series",
        "1",
        "--results",
        str(results),
    ]


def test_one_command_measures_and_prints_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "new-folder" / "results.jsonl"

    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        code = main(_run_arguments(path_1.address, path_2.address, results))

    assert code == 0
    lines = [json.loads(row) for row in results.read_text().splitlines()]
    # The wake, four timed streams, two calls and one call of the series.
    assert len(lines) == 8
    printed = capsys.readouterr().out
    assert str(results) in printed
    assert "Summary of 8 recorded requests" in printed
    assert "the wake: hello answer after" in printed
    assert "the SDK streams: pass (1 of 1 calls" in printed
    assert "calls to the Claude stream in this file: 3" in printed


def test_the_command_never_writes_over_a_results_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"
    results.write_text("the lines of another run\n")

    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        with pytest.raises(SystemExit) as stopped:
            main(_run_arguments(path_1.address, path_2.address, results))
        time.sleep(0.05)
        asked = path_1.requests + path_2.requests

    assert stopped.value.code == 2
    assert results.read_text() == "the lines of another run\n"
    assert asked == []
    assert "exists" in capsys.readouterr().err


def test_the_summary_is_made_again_from_a_results_file_with_no_request(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"

    with (
        path_stub(unit("render")) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        main(_run_arguments(path_1.address, path_2.address, results))
        first = capsys.readouterr().out
        asked = len(path_1.requests + path_2.requests)
        before = results.read_text()

        code = main(["--summary", str(results)])
        again = capsys.readouterr().out

        assert len(path_1.requests + path_2.requests) == asked == 8

    assert code == 0
    assert again.startswith("Summary of 8 recorded requests")
    assert again in first
    assert results.read_text() == before


def test_the_summary_of_recorded_lines_shows_their_verdicts(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = numbered([timed_line() for _ in range(10)])
    lines += numbered([claude_line() for _ in range(20)])
    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(row) + "\n" for row in lines))

    code = main(["--summary", str(results)])

    assert code == 0
    printed = capsys.readouterr().out
    assert "the timed stream is not buffered: pass (10 runs)" in printed
    assert "the timed stream with gzip asked: no result (no run)" in printed
    assert "the Claude stream passes through: pass (20 calls)" in printed
    assert "the Claude stream is not buffered: pass (20 valid runs" in printed


def test_the_command_refuses_a_results_file_of_the_m0_3_command(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(row) + "\n" for row in FOUR_RUNS))

    with pytest.raises(SystemExit) as stopped:
        main(["--summary", str(results)])

    assert stopped.value.code == 2
    assert "stream measurement" in capsys.readouterr().err


def test_a_failed_wake_ends_the_command_with_an_error_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"

    with (
        path_stub(lambda asked: json_reply({"detail": "down"}, 502)) as path_1,
        path_stub(unit("python-worker")) as path_2,
    ):
        code = main(_run_arguments(path_1.address, path_2.address, results))
        asked_2 = path_2.targets()

    assert code == 1
    assert asked_2 == []
    printed = capsys.readouterr().out
    assert "path-1 gave no hello answer, so the run stops here" in printed
    assert "the wake: no hello answer (error-status, HTTP 502)" in printed


def test_the_script_starts_as_one_command_from_any_folder(tmp_path: Path) -> None:
    results = tmp_path / "results.jsonl"
    lines = numbered([timed_line() for _ in range(2)])
    results.write_text("".join(json.dumps(row) + "\n" for row in lines))

    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--summary", str(results)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "Summary of 2 recorded requests" in done.stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="`caffeinate` is a tool of macOS")
def test_the_command_keeps_the_laptop_awake_while_it_measures(tmp_path: Path) -> None:
    def keepers() -> list[str]:
        """The `caffeinate` processes that wait for this process."""
        found = subprocess.run(
            ["pgrep", "-f", f"caffeinate .*-w {os.getpid()}$"],
            capture_output=True,
            text=True,
            check=False,
        )
        return found.stdout.split()

    seen: list[int] = []
    a_unit = unit("python-worker")

    def play(asked: Asked):
        seen.append(len(keepers()))
        return a_unit(asked)

    assert keepers() == []
    with path_stub(play) as path_2:
        main(
            ["--path2", path_2.address, "--timed", "1", "--gzip", "0", "--no-claude"]
            + ["--results", str(tmp_path / "results.jsonl")]
        )

    # One keeper during the request, and none after the run.
    assert seen == [1]
    assert keepers() == []
