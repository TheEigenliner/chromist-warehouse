"""Local HTTP servers that play a path, for the checks of the script.

The script is checked at its one seam: `GET /hello` over HTTP. A stub
stands where a deployed unit will stand, and it answers what the test
tells it to answer.
"""

import json
import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from measure import Settings, measure

PATH_1_IMPORTS = {"fastapi": "ok", "anthropic": "ok", "psycopg": "ok"}
PATH_2_IMPORTS = {"fastapi": "ok", "anthropic": "ok"}


@dataclass
class Reply:
    status: int = 200
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    # The seconds between two bytes of the body. Zero sends the body at once.
    drip_s: float = 0.0


def json_reply(body: object, status: int = 200) -> Reply:
    return Reply(
        status, json.dumps(body).encode(), {"content-type": "application/json"}
    )


def html_reply(text: str, status: int = 200) -> Reply:
    return Reply(status, text.encode(), {"content-type": "text/html; charset=utf-8"})


class FakeInstance:
    """One instance of a hello service, with the hello contract.

    An instance with a `wake_s` is asleep: it starts at its first request,
    after `wake_s` seconds. An instance with an `age_s` runs already.
    """

    def __init__(
        self,
        path: str = "render",
        wake_s: float | None = None,
        age_s: float = 600.0,
        rss_bytes: int | None = 104_857_600,
        imports: dict[str, str] | None = None,
        upstream_ms: str | None = None,
    ) -> None:
        self.path = path
        self.wake_s = wake_s
        self.started_at = None if wake_s is not None else time.monotonic() - age_s
        self.rss_bytes = rss_bytes
        self.imports = imports or (
            PATH_1_IMPORTS if path == "render" else PATH_2_IMPORTS
        )
        self.upstream_ms = upstream_ms
        self.instance_id = f"{id(self):032x}"
        self.request_count = 0
        self._lock = threading.Lock()

    def answer(self) -> Reply:
        with self._lock:
            if self.started_at is None:
                assert self.wake_s is not None
                time.sleep(self.wake_s)
                self.started_at = time.monotonic()
            self.request_count += 1
            body = {
                "path": self.path,
                "instance_id": self.instance_id,
                "request_count": self.request_count,
                "uptime_s": round(time.monotonic() - self.started_at, 3),
                "rss_bytes": self.rss_bytes,
                "imports": self.imports,
                "python": "3.13.12",
            }
        reply = json_reply(body)
        if self.upstream_ms is not None:
            reply.headers["x-upstream-ms"] = self.upstream_ms
        return reply


class Stub:
    """A local server. `play` gets the number of the request, from 1."""

    def __init__(self, play: Callable[[int], Reply]) -> None:
        self.play = play
        # The time, the method and the target of each request, in order.
        self.requests: list[tuple[float, str, str]] = []
        self._lock = threading.Lock()
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                with stub._lock:
                    stub.requests.append((time.monotonic(), self.command, self.path))
                    number = len(stub.requests)
                reply = stub.play(number)
                try:
                    self.send_response(reply.status)
                    for name, value in reply.headers.items():
                        self.send_header(name, value)
                    self.send_header("content-length", str(len(reply.body)))
                    self.end_headers()
                    if reply.drip_s:
                        for byte in reply.body:
                            self.wfile.write(bytes([byte]))
                            self.wfile.flush()
                            time.sleep(reply.drip_s)
                    else:
                        self.wfile.write(reply.body)
                except OSError:
                    # The script gave up on this request. The test reads that
                    # in the results file.
                    pass

            def log_message(self, format: str, *args: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.address = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(
            target=lambda: self._server.serve_forever(poll_interval=0.01),
            daemon=True,
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@contextmanager
def stub(play: Callable[[int], Reply]) -> Iterator[Stub]:
    server = Stub(play)
    server.start()
    try:
        yield server
    finally:
        server.stop()


def warm(path: str = "render", **fields) -> Callable[[int], Reply]:
    """Play one instance that runs already."""
    instance = FakeInstance(path, **fields)
    return lambda number: instance.answer()


def asleep(
    path: str = "render", wake_s: float = 0.05, **fields
) -> Callable[[int], Reply]:
    """Play a service that is asleep at every request: each one wakes a new instance."""
    return lambda number: FakeInstance(path, wake_s=wake_s, **fields).answer()


def closed_address() -> str:
    """Give an address on the laptop where nothing listens."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return f"http://127.0.0.1:{sock.getsockname()[1]}"


def quick(**fields) -> Settings:
    """The settings of a test: the waits of the spec, cut to a blink."""
    base = {
        "idle_s": 0.0,
        "wanted_runs": 1,
        "max_attempts": 1,
        "burst": 0,
        "retry_every_s": 0.02,
        "run_budget_s": 2.0,
    }
    return Settings(**{**base, **fields})


def run(tmp_path: Path, settings: Settings) -> list[dict]:
    """Run the measurement and give the lines of its results file."""
    results = tmp_path / "results.jsonl"
    measure(settings, results, say=lambda text: None)
    return [json.loads(row) for row in results.read_text().splitlines()]
