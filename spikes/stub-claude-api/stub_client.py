"""The handle of a running stub API, for the checks of the spike.

`running_stub` starts the stub as a real process and gives a `StubApi`.
A check tells the stub what to answer and reads the requests that it kept,
all over HTTP. It uses the standard library only.
"""

import json
import subprocess
import sys
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

STUB_FILE = Path(__file__).resolve().parent / "stub_api.py"


class StubApi:
    def __init__(self, base_url: str) -> None:
        # The address that a unit gets as the base address of the Claude API.
        self.base_url = base_url

    def _call(self, method: str, path: str, body: dict | None = None) -> bytes:
        data = None if body is None else json.dumps(body).encode()
        call = urllib.request.Request(
            f"{self.base_url}{path}", data=data, method=method
        )
        with urllib.request.urlopen(call, timeout=10) as response:
            return response.read()

    def requests_text(self) -> str:
        """Everything that the stub kept, as the stub gives it."""
        return self._call("GET", "/_stub/requests").decode()

    def requests(self) -> list[dict]:
        """Every request that the stub got, in order. Control calls are not in it."""
        return json.loads(self.requests_text())["requests"]

    def answer_with_error(self, status: int, error_type: str) -> None:
        """Answer each Messages request with an error status from now on."""
        self._call(
            "POST", "/_stub/mode", {"mode": "error", "status": status, "type": error_type}
        )

    def break_after(self, events: int) -> None:
        """Close the connection after this number of events, with no end."""
        self._call("POST", "/_stub/mode", {"mode": "break", "after_events": events})

    def send_error_event_after(self, events: int, error_type: str) -> None:
        """Send an `error` event after this number of events, then stop."""
        self._call(
            "POST",
            "/_stub/mode",
            {"mode": "error-event", "after_events": events, "type": error_type},
        )

    def give_no_answer(self) -> None:
        """Close the connection of each Messages request, with no answer."""
        self._call("POST", "/_stub/mode", {"mode": "no-answer"})

    def reset(self) -> None:
        """Forget every request, and answer with the recorded stream again."""
        self._call("POST", "/_stub/reset")


@contextmanager
def running_stub(gap_ms: int | None = None) -> Iterator[StubApi]:
    """Start one stub API on a free port of the loopback address."""
    command = [sys.executable, str(STUB_FILE), "--port", "0"]
    if gap_ms is not None:
        command += ["--gap-ms", str(gap_ms)]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE)
    try:
        assert proc.stdout is not None
        # The stub prints one line when it listens: the port that it got.
        first_line = proc.stdout.readline()
        if not first_line:
            raise AssertionError(f"the stub stopped with code {proc.wait()}")
        port = json.loads(first_line)["port"]
        yield StubApi(f"http://127.0.0.1:{port}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        if proc.stdout is not None:
            proc.stdout.close()
