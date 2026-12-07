"""Checks of the hello service at its one seam: `GET /hello` over HTTP.

Each test starts the service as a real process, on a port that the test
gives it, as a host does. The tests read only what the service answers.
"""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

import pytest

SERVICE_DIR = Path(__file__).resolve().parent.parent
START_TIMEOUT_S = 20

ALL_IMPORTS_OK = {"fastapi": "ok", "anthropic": "ok", "psycopg": "ok"}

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
            raise AssertionError(f"the service stopped with code {proc.returncode}")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.05)
    raise AssertionError(f"the service did not listen on port {port}")


@contextmanager
def running_service(
    shadow_dir: Path | None = None,
    extra_env: dict[str, str] | None = None,
    output: BinaryIO | None = None,
) -> Iterator[str]:
    """Start one instance of the service and give its base URL.

    `shadow_dir` goes on the import path before the installed libraries,
    so a test can put a broken library in front of the real one.
    `extra_env` adds variables that a host can set. `output` gets what the
    service writes to its standard output and to its standard error.
    """
    port = _free_port()
    # The host gives the port. The laptop binds to the loopback address only.
    env = {**os.environ, "PORT": str(port), "HELLO_BIND_HOST": "127.0.0.1"}
    env.update(extra_env or {})
    if shadow_dir is not None:
        env["PYTHONPATH"] = str(shadow_dir)
    proc = subprocess.Popen(
        [sys.executable, "main.py"],
        cwd=SERVICE_DIR,
        env=env,
        stdout=output,
        stderr=subprocess.STDOUT if output is not None else None,
    )
    try:
        _wait_until_listening(proc, port)
        yield f"http://127.0.0.1:{port}"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


@pytest.fixture
def service() -> Iterator[str]:
    with running_service() as base_url:
        yield base_url


def break_library(shadow_dir: Path, name: str, error: str) -> None:
    """Put a library in `shadow_dir` that raises `error` when it is imported."""
    package = shadow_dir / name
    package.mkdir()
    (package / "__init__.py").write_text(f"raise {error}('broken by the test')\n")


def get_hello(base_url: str) -> tuple[int, str, dict]:
    with urllib.request.urlopen(f"{base_url}/hello", timeout=10) as response:
        content_type = response.headers.get("content-type", "")
        return response.status, content_type, json.load(response)


def test_hello_answers_200_with_every_field_of_the_contract(service: str) -> None:
    status, content_type, body = get_hello(service)

    assert status == 200
    assert content_type.startswith("application/json")
    assert set(body) == CONTRACT_FIELDS
    assert body["path"] == "render"
    assert isinstance(body["instance_id"], str) and body["instance_id"]
    assert body["request_count"] == 1
    assert isinstance(body["uptime_s"], (int, float))
    assert 0 <= body["uptime_s"] < START_TIMEOUT_S + 10
    assert body["imports"] == ALL_IMPORTS_OK
    # The pinned version is the independent source of truth for `python`.
    pinned = (SERVICE_DIR / ".python-version").read_text().strip()
    assert body["python"] == pinned
    if sys.platform == "linux":
        assert isinstance(body["rss_bytes"], int) and body["rss_bytes"] > 0
    else:
        assert body["rss_bytes"] is None or (
            isinstance(body["rss_bytes"], int) and body["rss_bytes"] > 0
        )


def test_second_request_gives_the_same_instance_and_count_2(service: str) -> None:
    _, _, first = get_hello(service)
    _, _, second = get_hello(service)

    assert second["instance_id"] == first["instance_id"]
    assert first["request_count"] == 1
    assert second["request_count"] == 2
    assert second["uptime_s"] >= first["uptime_s"]


def test_each_instance_makes_its_own_instance_id() -> None:
    with running_service() as one, running_service() as other:
        _, _, from_one = get_hello(one)
        _, _, from_other = get_hello(other)

    assert from_one["instance_id"] != from_other["instance_id"]
    assert from_one["request_count"] == 1
    assert from_other["request_count"] == 1


@pytest.mark.parametrize(
    ("library", "error"),
    [("anthropic", "ImportError"), ("psycopg", "RuntimeError")],
)
def test_a_failed_import_is_named_and_does_not_stop_the_service(
    tmp_path: Path, library: str, error: str
) -> None:
    break_library(tmp_path, library, error)

    with running_service(shadow_dir=tmp_path) as base_url:
        status, _, body = get_hello(base_url)

    expected = {**ALL_IMPORTS_OK, library: error}
    assert status == 200
    assert body["imports"] == expected


def test_a_failed_import_of_fastapi_does_not_stop_the_service(tmp_path: Path) -> None:
    break_library(tmp_path, "fastapi", "ImportError")

    with running_service(shadow_dir=tmp_path) as base_url:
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
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code


@pytest.mark.parametrize("path", ["/", "/docs", "/redoc", "/openapi.json", "/other"])
def test_the_service_has_one_endpoint_only(service: str, path: str) -> None:
    assert _status_of(f"{service}{path}") == 404


def test_a_worker_count_from_the_host_does_not_change_the_one_process() -> None:
    # Uvicorn reads `WEB_CONCURRENCY` when the code gives no worker count.
    with running_service(extra_env={"WEB_CONCURRENCY": "2"}) as base_url:
        _, _, first = get_hello(base_url)
        _, _, second = get_hello(base_url)

    assert second["instance_id"] == first["instance_id"]
    assert second["request_count"] == 2
