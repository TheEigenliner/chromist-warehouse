"""The local units of the M0-4 spike, started as real processes for a check.

The hello service of path 1 runs from its own folder. The Python Worker of
path 2 runs with its local tool in a work copy outside the repository. A
stub API stands at the base address of the Claude API. The address of the
stub and the stub key go to a unit on its command or in the environment of
its process, and no file holds them.
"""

import importlib.util
import os
import signal
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SPIKES_DIR = Path(__file__).resolve().parents[2]
HELLO_RENDER_DIR = SPIKES_DIR / "hello-render"
PYTHON_WORKER_DIR = SPIKES_DIR / "hello-python-worker"

# Plain text, and not a secret: the stub API takes any key.
STUB_KEY = "stub-key-that-is-not-a-secret"
START_TIMEOUT_S = 120
STOP_TIMEOUT_S = 15


def clean_env() -> dict[str, str]:
    """The environment for a unit: no setting of the Anthropic SDK from the shell.

    A key or a base address of the owner's shell must not reach a unit.
    `VIRTUAL_ENV` of the caller would point uv at the wrong environment.
    """
    return {
        name: value
        for name, value in os.environ.items()
        if not name.startswith("ANTHROPIC_") and name != "VIRTUAL_ENV"
    }


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_until_listening(proc: subprocess.Popen, port: int) -> None:
    # A plain TCP connect, so the wait is no request to the unit.
    deadline = time.monotonic() + START_TIMEOUT_S
    while True:
        assert proc.poll() is None, "the unit stopped"
        assert time.monotonic() < deadline, "the unit did not listen"
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.1)


def _stop_group(proc: subprocess.Popen) -> None:
    """Stop a process with every process that it started."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        try:
            proc.wait(timeout=STOP_TIMEOUT_S)
            break
        except subprocess.TimeoutExpired:
            continue
    # The leader is gone. Its group can still hold the runtime for a moment.
    deadline = time.monotonic() + STOP_TIMEOUT_S
    while time.monotonic() < deadline:
        try:
            os.killpg(proc.pid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.1)
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def sync_hello_render() -> None:
    """Install the libraries of the hello service of path 1, from its lock file."""
    subprocess.run(
        ["uv", "sync", "--locked"],
        cwd=HELLO_RENDER_DIR,
        env=clean_env(),
        check=True,
        capture_output=True,
        timeout=300,
    )


@contextmanager
def running_hello_render(stub_url: str, key: str | None = STUB_KEY) -> Iterator[str]:
    """Start the hello service of path 1 against the stub. Give its address."""
    port = free_port()
    env = clean_env()
    env.update(PORT=str(port), HELLO_BIND_HOST="127.0.0.1", ANTHROPIC_BASE_URL=stub_url)
    if key is not None:
        env["ANTHROPIC_API_KEY"] = key
    service = subprocess.Popen(
        [".venv/bin/python", "main.py"],
        cwd=HELLO_RENDER_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        _wait_until_listening(service, port)
        yield f"http://127.0.0.1:{port}"
    finally:
        _stop_group(service)


def _workcopy_module():
    """Load `workcopy.py` of the Python Worker, which is no package."""
    spec = importlib.util.spec_from_file_location(
        "python_worker_workcopy", PYTHON_WORKER_DIR / "workcopy.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_python_worker_copy(target: Path) -> Path:
    """Make a work copy of the Python Worker outside the repository."""
    return _workcopy_module().make_work_copy(target)


@contextmanager
def running_python_worker(work_copy: Path, stub_url: str) -> Iterator[str]:
    """Start the Python Worker with its local tool, against the stub."""
    port = free_port()
    command = ["uv", "run", "pywrangler", "dev", "--ip", "127.0.0.1"]
    command += ["--port", str(port), "--inspector-port", str(free_port())]
    command += ["--var", f"ANTHROPIC_BASE_URL:{stub_url}"]
    command += ["--var", f"ANTHROPIC_API_KEY:{STUB_KEY}"]
    env = clean_env()
    env["WRANGLER_SEND_METRICS"] = "false"
    worker = subprocess.Popen(
        command,
        cwd=work_copy,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        _wait_until_listening(worker, port)
        yield f"http://127.0.0.1:{port}"
    finally:
        _stop_group(worker)


@contextmanager
def holding_proxy(upstream: str) -> Iterator[str]:
    """A hop that holds a stream back.

    It reads the whole answer of the upstream, and only then it sends the
    status, the content type and the body on. So every event of a stream
    reaches the caller at the same moment.
    """

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            try:
                with urllib.request.urlopen(upstream + self.path, timeout=60) as found:
                    status, headers, body = found.status, found.headers, found.read()
            except urllib.error.HTTPError as found:
                status, headers, body = found.code, found.headers, found.read()
            self.send_response(status)
            self.send_header("content-type", headers.get("content-type", ""))
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(
        target=lambda: server.serve_forever(poll_interval=0.01), daemon=True
    )
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
