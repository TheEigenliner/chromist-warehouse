"""The check of the script against the hello service of path 1 on the laptop.

It is row 3 of "Checks before the deploy" in the M0-3 spec. The service is
the real one of this spike, started as a process, with no idle time. It
ran before the first request, so no run can count as a wake.
"""

import json
import os
import re
import socket
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from measure import main

HELLO_DIR = Path(__file__).resolve().parents[2] / "hello-render"
START_TIMEOUT_S = 30


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def local_hello_service() -> Iterator[str]:
    """Start the hello service of path 1 and give its address."""
    env = {key: value for key, value in os.environ.items() if key != "VIRTUAL_ENV"}
    # The service has its own dependency list and its own environment.
    subprocess.run(
        ["uv", "sync", "--locked"],
        cwd=HELLO_DIR,
        env=env,
        check=True,
        capture_output=True,
        timeout=300,
    )
    port = _free_port()
    env.update(PORT=str(port), HELLO_BIND_HOST="127.0.0.1")
    service = subprocess.Popen([".venv/bin/python", "main.py"], cwd=HELLO_DIR, env=env)
    try:
        # A plain TCP connect, so the wait adds nothing to `request_count`.
        deadline = time.monotonic() + START_TIMEOUT_S
        while True:
            assert service.poll() is None, "the hello service stopped"
            assert time.monotonic() < deadline, "the hello service did not listen"
            try:
                socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.05)
        yield f"http://127.0.0.1:{port}"
    finally:
        service.terminate()
        try:
            service.wait(timeout=10)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()


def test_with_no_idle_time_every_run_is_warm_and_the_summary_gives_no_wake_time(
    local_hello_service: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    results = tmp_path / "results.jsonl"

    code = main(
        ["--path1", local_hello_service, "--idle-minutes", "0", "--max-attempts", "4"]
        + ["--burst", "3", "--results", str(results)]
    )

    assert code == 0
    lines = [json.loads(row) for row in results.read_text().splitlines()]
    # Four attempts and three requests of the burst, all to one instance.
    assert [line["request_count"] for line in lines] == [1, 2, 3, 4, 5, 6, 7]
    assert all(line["hello"] and line["status"] == 200 for line in lines)
    assert len({line["instance_id"] for line in lines}) == 1
    printed = capsys.readouterr().out
    run_rows = re.findall(r"^ *run \d+: (.*?)\. ", printed, flags=re.MULTILINE)
    assert run_rows == ["warm, not valid"] * 4
    assert "cold runs: 0 valid cold runs, so no wake time" in printed
    assert "the number of runs: fail (0 valid cold runs in 4 attempts" in printed
    assert "the wake time: no result" in printed
    assert "the imports: pass" in printed
    # No median of a wake: the only times are those of the burst.
    assert len(re.findall(r"median", printed)) == 1
