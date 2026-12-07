"""Checks of the command: its arguments, its results file and its summary."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from recorded import FOUR_RUNS
from stubs import FakeInstance, Reply, stub, warm

from measure import main, settings_from

SCRIPT = Path(__file__).resolve().parent.parent / "measure.py"


def test_the_defaults_are_those_of_the_spec() -> None:
    settings, _ = settings_from(
        ["--path1", "https://one.example", "--path2", "https://two.example"]
    )

    assert settings.path_1 == "https://one.example"
    assert settings.path_2 == "https://two.example"
    # 20 minutes, 10 runs, 15 attempts and 20 requests.
    assert settings.idle_s == 1200
    assert settings.wanted_runs == 10
    assert settings.max_attempts == 15
    assert settings.burst == 20
    # Again every 2 seconds, for up to 180 seconds in total.
    assert settings.retry_every_s == 2
    assert settings.run_budget_s == 180


def test_the_command_takes_each_setting() -> None:
    settings, results = settings_from(
        [
            "--path2",
            "http://127.0.0.1:8787",
            "--idle-minutes",
            "0.5",
            "--runs",
            "3",
            "--max-attempts",
            "4",
            "--burst",
            "5",
            "--results",
            "somewhere/file.jsonl",
        ]
    )

    assert settings.path_1 is None
    assert settings.path_2 == "http://127.0.0.1:8787"
    assert (settings.idle_s, settings.wanted_runs) == (30, 3)
    assert (settings.max_attempts, settings.burst) == (4, 5)
    assert results == Path("somewhere/file.jsonl")


def test_the_default_results_file_is_beside_the_script_and_named_by_the_time() -> None:
    _, results = settings_from(["--path1", "https://one.example"])

    assert results.parent == SCRIPT.parent / "results"
    assert re.fullmatch(r"run-\d{8}T\d{6}Z\.jsonl", results.name)


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["--path1", "one.example"],
        ["--path1", "ftp://one.example"],
        ["--path1", "https://one.example:80a"],
        ["--path1", "https://one.example", "--runs", "0"],
        ["--path1", "https://one.example", "--idle-minutes", "-1"],
        ["--path1", "https://one.example", "--max-attempts", "0"],
        ["--path1", "https://one.example", "--burst", "-1"],
    ],
)
def test_the_command_refuses_arguments_that_it_cannot_use(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        main(arguments)

    assert stopped.value.code == 2
    assert "error" in capsys.readouterr().err


def test_one_command_measures_and_prints_the_summary(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "new-folder" / "results.jsonl"

    with stub(warm("render")) as path_1:
        code = main(
            [
                "--path1",
                path_1.address,
                "--idle-minutes",
                "0",
                "--runs",
                "1",
                "--max-attempts",
                "2",
                "--burst",
                "3",
                "--results",
                str(results),
            ]
        )

    assert code == 0
    assert len(results.read_text().splitlines()) == 5
    printed = capsys.readouterr().out
    assert "Summary of 5 recorded requests" in printed
    assert "run 2: warm, not valid" in printed
    assert "no wake time" in printed
    assert str(results) in printed


def test_the_command_never_writes_over_a_results_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"
    results.write_text("the lines of another run\n")

    with stub(warm("render")) as path_1:
        with pytest.raises(SystemExit) as stopped:
            main(
                [
                    "--path1",
                    path_1.address,
                    "--idle-minutes",
                    "0",
                    "--results",
                    str(results),
                ]
            )
        asked = len(path_1.requests)

    assert stopped.value.code == 2
    assert results.read_text() == "the lines of another run\n"
    assert asked == 0
    assert "exists" in capsys.readouterr().err


def test_the_summary_is_made_again_from_a_results_file_with_no_request(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(row) + "\n" for row in FOUR_RUNS))
    before = results.read_text()

    code = main(["--summary", str(results)])

    assert code == 0
    printed = capsys.readouterr().out
    verdicts = re.findall(
        r"^ *run \d+: (pass|fail|warm, not valid)\b", printed, flags=re.MULTILINE
    )
    assert verdicts == ["pass", "fail", "warm, not valid", "fail"]
    assert "the number of runs: fail (3 valid cold runs in 4 attempts" in printed
    assert results.read_text() == before


def test_the_summary_of_a_run_is_the_same_when_it_is_made_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"
    asleep_then_warm = FakeInstance("render", wake_s=0.05)

    with stub(lambda number: asleep_then_warm.answer()) as path_1:
        main(
            ["--path1", path_1.address, "--idle-minutes", "0", "--runs", "1"]
            + ["--max-attempts", "1", "--burst", "2", "--results", str(results)]
        )
        first = capsys.readouterr().out
        asked = len(path_1.requests)

        main(["--summary", str(results), "--runs", "1"])
        again = capsys.readouterr().out

        assert len(path_1.requests) == asked == 3

    assert "the number of runs: pass (1 valid cold runs in 1 attempts)" in again
    assert again in first


def test_the_script_starts_as_one_command_from_any_folder(tmp_path: Path) -> None:
    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(row) + "\n" for row in FOUR_RUNS))

    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--summary", str(results)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert done.returncode == 0, done.stderr
    assert "Summary of 5 recorded requests" in done.stdout


@pytest.mark.skipif(sys.platform != "darwin", reason="`caffeinate` is a tool of macOS")
def test_the_script_keeps_the_laptop_awake_while_it_measures(tmp_path: Path) -> None:
    def keepers() -> list[str]:
        """The `caffeinate` processes that wait for this process."""
        found = subprocess.run(
            ["pgrep", "-f", f"caffeinate .*-w {os.getpid()}$"],
            capture_output=True,
            text=True,
            check=False,
        )
        return found.stdout.split()

    seen: list[list[str]] = []

    def play(number: int) -> Reply:
        seen.append(keepers())
        return FakeInstance("render").answer()

    assert keepers() == []
    with stub(play) as path_1:
        main(
            ["--path1", path_1.address, "--idle-minutes", "0", "--max-attempts", "1"]
            + ["--burst", "1", "--results", str(tmp_path / "results.jsonl")]
        )

    # One keeper during each request, and none after the run.
    assert [len(found) for found in seen] == [1, 1]
    assert keepers() == []
