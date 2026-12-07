"""Checks of the hello service of path 2 at its one seam: `GET /hello` over HTTP.

Each test starts the Worker with the local tool, `pywrangler dev`, as a real
process, and reads only what the Worker answers. The tool runs in a work copy
of this folder, outside the repository, because some tests break a library.
"""

import json
import os
import re
import signal
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

import pytest

from workcopy import make_work_copy, tool_env

START_TIMEOUT_S = 120
STOP_TIMEOUT_S = 15
REQUEST_TIMEOUT_S = 60
# The time with no request between the start of the Worker and its first
# request. An instance that starts at its first request is younger than this.
QUIET_BEFORE_FIRST_REQUEST_S = 3

ALL_IMPORTS_OK = {"fastapi": "ok", "anthropic": "ok"}

CONTRACT_FIELDS = {
    "path",
    "instance_id",
    "request_count",
    "uptime_s",
    "rss_bytes",
    "imports",
    "python",
}


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_until_listening(proc: subprocess.Popen, port: int) -> None:
    # A plain TCP connect, so the wait adds nothing to `request_count`.
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise AssertionError(f"the local tool stopped with code {proc.returncode}")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.1)
    raise AssertionError(f"the Worker did not listen on port {port}")


def _group_is_gone(proc: subprocess.Popen) -> bool:
    proc.poll()  # Collect the leader, or its group never looks empty.
    try:
        os.killpg(proc.pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


def _stop(proc: subprocess.Popen) -> None:
    # The tool starts wrangler, and wrangler starts the runtime. The whole
    # group must stop, not only its leader, so no runtime process stays behind.
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        deadline = time.monotonic() + STOP_TIMEOUT_S
        while time.monotonic() < deadline:
            if _group_is_gone(proc):
                return
            time.sleep(0.1)
    assert _group_is_gone(proc), "a process of the local tool did not stop"


@contextmanager
def running_worker(
    work_copy: Path,
    settings: dict[str, str] | None = None,
    output: BinaryIO | None = None,
) -> Iterator[str]:
    """Start one instance of the Worker with the local tool. Give its base URL.

    `settings` reach the Worker as environment bindings. They go on the
    command of the local tool, and no file holds them. `output` gets what
    the tool and the Worker write to standard output and to standard error.
    """
    port = _free_port()
    command = ["uv", "run", "pywrangler", "dev", "--ip", "127.0.0.1"]
    command += ["--port", str(port), "--inspector-port", str(_free_port())]
    for name, value in (settings or {}).items():
        command += ["--var", f"{name}:{value}"]
    proc = subprocess.Popen(
        command,
        cwd=work_copy,
        env=tool_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL if output is None else output,
        stderr=None if output is None else subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        _wait_until_listening(proc, port)
        yield f"http://127.0.0.1:{port}"
    finally:
        _stop(proc)


@pytest.fixture
def worker(work_copy: Path) -> Iterator[str]:
    with running_worker(work_copy) as base_url:
        yield base_url


@contextmanager
def broken_library(work_copy: Path, name: str, error: str) -> Iterator[None]:
    """Make a bundled library raise `error` when the Worker imports it."""
    init_file = work_copy / "python_modules" / name / "__init__.py"
    original = init_file.read_text()
    init_file.write_text(f"raise {error}('broken by the test')\n")
    try:
        yield
    finally:
        init_file.write_text(original)


def get_hello(base_url: str) -> tuple[int, str, dict]:
    url = f"{base_url}/hello"
    with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT_S) as response:
        content_type = response.headers.get("content-type", "")
        return response.status, content_type, json.load(response)


def test_hello_answers_200_with_every_field_of_the_contract(worker: str) -> None:
    status, content_type, body = get_hello(worker)

    assert status == 200
    assert content_type.startswith("application/json")
    assert set(body) == CONTRACT_FIELDS
    assert body["path"] == "python-worker"
    assert isinstance(body["instance_id"], str) and body["instance_id"]
    assert body["request_count"] == 1
    assert isinstance(body["uptime_s"], (int, float))
    # A Python Worker cannot read its resident memory.
    assert body["rss_bytes"] is None
    # No Postgres driver on this path: FastAPI and the Anthropic SDK only.
    assert body["imports"] == ALL_IMPORTS_OK
    # The runtime chooses the version, so the test knows its form only.
    assert re.fullmatch(r"3\.\d+\.\d+", body["python"])


def test_the_instance_starts_at_its_first_request(worker: str) -> None:
    # The module of the Worker can be loaded long before the first request:
    # Cloudflare loads it once, at deploy time. A start value from that
    # moment would be wrong in every isolate.
    time.sleep(QUIET_BEFORE_FIRST_REQUEST_S)

    _, _, body = get_hello(worker)

    assert body["request_count"] == 1
    assert 0 <= body["uptime_s"] < QUIET_BEFORE_FIRST_REQUEST_S


def test_second_request_gives_the_same_instance_and_count_2(worker: str) -> None:
    _, _, first = get_hello(worker)
    time.sleep(1)
    _, _, second = get_hello(worker)

    assert second["instance_id"] == first["instance_id"]
    assert first["request_count"] == 1
    assert second["request_count"] == 2
    # The clock of an instance runs on between two requests.
    assert second["uptime_s"] > first["uptime_s"]


def test_each_instance_makes_its_own_instance_id(work_copy: Path) -> None:
    with running_worker(work_copy) as one, running_worker(work_copy) as other:
        _, _, from_one = get_hello(one)
        _, _, from_other = get_hello(other)

    assert from_one["instance_id"] != from_other["instance_id"]
    assert from_one["request_count"] == 1
    assert from_other["request_count"] == 1


@pytest.mark.parametrize("error", ["ImportError", "RuntimeError"])
def test_a_failed_import_is_named_and_does_not_stop_the_service(
    work_copy: Path, error: str
) -> None:
    with broken_library(work_copy, "anthropic", error):
        with running_worker(work_copy) as base_url:
            status, _, body = get_hello(base_url)

    assert status == 200
    assert body["imports"] == {**ALL_IMPORTS_OK, "anthropic": error}


def test_a_failed_import_of_fastapi_does_not_stop_the_service(work_copy: Path) -> None:
    with broken_library(work_copy, "fastapi", "ImportError"):
        with running_worker(work_copy) as base_url:
            status, content_type, first = get_hello(base_url)
            _, _, second = get_hello(base_url)

    assert status == 200
    assert content_type.startswith("application/json")
    assert set(first) == CONTRACT_FIELDS
    assert first["imports"] == {**ALL_IMPORTS_OK, "fastapi": "ImportError"}
    assert second["instance_id"] == first["instance_id"]
    assert second["request_count"] == 2


def _status_of(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=REQUEST_TIMEOUT_S) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


def test_the_service_has_one_endpoint_only(worker: str) -> None:
    for path in ["/", "/docs", "/redoc", "/openapi.json", "/other"]:
        assert _status_of(f"{worker}{path}") == 404, path


def test_a_work_copy_inside_the_repository_is_refused() -> None:
    # A copy inside the repository would be a second, untracked Worker folder.
    inside = Path(__file__).resolve().parent.parent / "work-copy"

    with pytest.raises(ValueError):
        make_work_copy(inside)

    assert not inside.exists()
