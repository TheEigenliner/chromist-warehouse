"""Local HTTP servers that play a path with its stream routes.

The stream measurement is checked at its one seam: the three routes of a
path over HTTP. A stub stands where a deployed unit will stand. It answers
what the test tells it to answer, and it keeps what it was asked.
"""

import json
import threading
import time
import zlib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from stream_recorded import CLAUDE_END
from stub_api import MARKER
from stubs import FakeInstance, Reply

from streams import StreamSettings, measure_streams

# `MARKER` is a text that no line of a results file may hold. `CLAUDE_END`
# holds the fields of the `end` event, as a unit gives them with the stub API.
__all__ = ["CLAUDE_END", "MARKER"]


@dataclass
class Stream:
    """A stream answer. Each part goes out as one chunk, after its wait."""

    parts: list[tuple[float, bytes]]
    status: int = 200
    headers: dict[str, str] = field(
        default_factory=lambda: {
            "content-type": "text/event-stream; charset=utf-8",
            "cache-control": "no-store",
        }
    )
    # "flush": gzip, and each part reaches the caller at once.
    # "hold": gzip, and the compressor holds the parts back until the end.
    gzip: str | None = None
    # False closes the connection with no last chunk.
    complete: bool = True


@dataclass
class Asked:
    """One request that a stub got."""

    target: str
    headers: dict[str, str]
    started: float
    ended: float | None = None


def event(name: str, data: dict) -> bytes:
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


def timed_stream(gap_s: float = 0.01, ticks: int = 20, end: bool = True) -> Stream:
    """The timed stream of the contract, with a gap that a test chooses."""
    parts = [
        (gap_s if i > 1 else 0.0, event("tick", {"i": i, "unit_ms": (i - 1) * 250}))
        for i in range(1, ticks + 1)
    ]
    if end:
        parts.append((0.0, event("end", {"ticks": ticks})))
    return Stream(parts)


def claude_stream(
    gap_s: float = 0.01,
    deltas: int = 20,
    unit_gap_ms: int = 40,
    text: str = "one\ntwo\nthree\n",
    end: dict | None = None,
) -> Stream:
    """The Claude stream of the contract: the deltas, and then the `end` event."""
    parts = [
        (
            gap_s if i > 1 else 0.0,
            event("delta", {"i": i, "unit_ms": (i - 1) * unit_gap_ms, "text": text}),
        )
        for i in range(1, deltas + 1)
    ]
    parts.append((0.0, event("end", {**CLAUDE_END, "deltas": deltas, **(end or {})})))
    return Stream(parts)


class PathStub:
    """A local server. `play` gets each request and gives its answer."""

    def __init__(self, play: Callable[[Asked], Reply | Stream]) -> None:
        self.play = play
        self.requests: list[Asked] = []
        self._lock = threading.Lock()
        stub = self

        class Handler(BaseHTTPRequestHandler):
            # HTTP/1.1, so a stream goes out in chunks.
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:
                with stub._lock:
                    asked = Asked(
                        self.path,
                        {name.lower(): value for name, value in self.headers.items()},
                        time.monotonic(),
                    )
                    stub.requests.append(asked)
                self.close_connection = True
                try:
                    answer = stub.play(asked)
                    if isinstance(answer, Stream):
                        self._send_stream(answer)
                    else:
                        self._send_reply(answer)
                except OSError:
                    # The script gave up on this request. The test reads that
                    # in the results file.
                    pass
                finally:
                    asked.ended = time.monotonic()

            def _send_reply(self, reply: Reply) -> None:
                self.send_response(reply.status)
                for name, value in reply.headers.items():
                    self.send_header(name, value)
                self.send_header("content-length", str(len(reply.body)))
                self.end_headers()
                self.wfile.write(reply.body)

            def _send_stream(self, stream: Stream) -> None:
                self.send_response(stream.status)
                for name, value in stream.headers.items():
                    self.send_header(name, value)
                if stream.gzip:
                    self.send_header("content-encoding", "gzip")
                self.send_header("transfer-encoding", "chunked")
                self.end_headers()
                self.wfile.flush()
                packer = zlib.compressobj(wbits=31) if stream.gzip else None
                for wait_s, data in stream.parts:
                    time.sleep(wait_s)
                    if packer is not None:
                        data = packer.compress(data)
                        if stream.gzip == "flush":
                            data += packer.flush(zlib.Z_SYNC_FLUSH)
                    self._send_chunk(data)
                if packer is not None:
                    self._send_chunk(packer.flush())
                if stream.complete:
                    self.wfile.write(b"0\r\n\r\n")

            def _send_chunk(self, data: bytes) -> None:
                if data:
                    self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                    self.wfile.flush()

            def log_message(self, format: str, *args: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        self.address = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(
            target=lambda: self._server.serve_forever(poll_interval=0.01),
            daemon=True,
        )

    def targets(self) -> list[str]:
        return [asked.target for asked in self.requests]

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@contextmanager
def path_stub(play: Callable[[Asked], Reply | Stream]) -> Iterator[PathStub]:
    server = PathStub(play)
    server.start()
    try:
        yield server
    finally:
        server.stop()


def unit(
    hello: str = "render",
    timed: Callable[[], Reply | Stream] = timed_stream,
    claude: Callable[[], Reply | Stream] = claude_stream,
    gzips: bool = False,
) -> Callable[[Asked], Reply | Stream]:
    """Play one warm unit with the three routes of a path.

    With `gzips`, the unit compresses a stream for a caller that asks for
    gzip, and each event still goes out at once.
    """
    instance = FakeInstance(hello)
    routes = {"/stream/timed": timed, "/stream/claude": claude}

    def play(asked: Asked) -> Reply | Stream:
        if asked.target == "/hello":
            return instance.answer()
        if asked.target not in routes:
            return Reply(404, b"{}", {"content-type": "application/json"})
        answer = routes[asked.target]()
        wants_gzip = "gzip" in asked.headers.get("accept-encoding", "")
        if gzips and wants_gzip and isinstance(answer, Stream) and not answer.gzip:
            answer.gzip = "flush"
        return answer

    return play


def quick(**fields) -> StreamSettings:
    """The settings of a test: no request of any step, and no wait.

    A test names the steps that it wants, each with its count.
    """
    base = {
        "timed_runs": 0,
        "gzip_runs": 0,
        "claude_calls": 0,
        "series_calls": 0,
        "claude_every_s": 0.0,
        "series_every_s": 0.0,
        "wake_budget_s": 2.0,
        "stream_budget_s": 2.0,
    }
    return StreamSettings(**{**base, **fields})


def run(tmp_path: Path, settings: StreamSettings) -> list[dict]:
    """Run the stream measurement and give the lines of its results file."""
    results = tmp_path / "results.jsonl"
    measure_streams(settings, results, say=lambda text: None)
    return [json.loads(row) for row in results.read_text().splitlines()]


def of_step(lines: list[dict], step: str, path: str | None = None) -> list[dict]:
    return [
        row
        for row in lines
        if row["step"] == step and (path is None or row["path"] == path)
    ]
