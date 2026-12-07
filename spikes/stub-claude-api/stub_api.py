"""A stub of the Claude API, for the local checks of the M0-4 spike.

Test code, and throwaway code. It stands at the base address of the Claude
API. It answers the Messages request with one recorded stream of
server-sent events, in the event order of the streaming page of the Claude
API (https://platform.claude.com/docs/en/build-with-claude/streaming, read
on 2026-12-07). It calls no other host, and it uses the standard library
only.

Run it: `python stub_api.py --port 0`. It prints one line when it listens,
`{"port": <the port>}`, and it binds to the loopback address only.
"""

import argparse
import json
import threading
import time
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "claude-haiku-5-5"
INPUT_TOKENS = 24
OUTPUT_TOKENS = 187
STOP_REASON = "end_turn"

# Every id of the stub holds this marker. A check then proves that a unit
# relays no id and no header of the answer: the marker is in no response.
MARKER = "STUBMARK"
# The response headers of the Claude API that carry an id.
ID_HEADERS = {
    "request-id": f"req_{MARKER}01",
    "anthropic-organization-id": f"00000000-0000-4000-8000-{MARKER}0001",
    "anthropic-workspace-id": f"wrkspc_{MARKER}01",
}

# The headers that can carry a key. The stub keeps that one was present,
# and it never keeps a value.
KEY_HEADERS = ("x-api-key", "authorization")

_UNITS = (
    "one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty", 60: "sixty"}


def _in_words(number: int) -> str:
    if number < 20:
        return _UNITS[number - 1]
    tens, unit = number - number % 10, number % 10
    return _TENS[tens] if unit == 0 else f"{_TENS[tens]}-{_UNITS[unit - 1]}"


_LINES = [f"{_in_words(number)}\n" for number in range(1, 61)]
# The recorded answer to the counting task: 20 text deltas of three lines.
TEXT_DELTAS = ["".join(_LINES[first : first + 3]) for first in range(0, 60, 3)]


def recorded_events() -> list[dict]:
    """The events of the recorded stream, in the order of the API."""
    message = {
        "id": f"msg_{MARKER}01",
        "type": "message",
        "role": "assistant",
        "content": [],
        "model": MODEL,
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {"input_tokens": INPUT_TOKENS, "output_tokens": 1},
    }
    return [
        {"type": "message_start", "message": message},
        {
            "type": "content_block_start",
            "index": 0,
            "content_block": {"type": "text", "text": ""},
        },
        {"type": "ping"},
        *(
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": text},
            }
            for text in TEXT_DELTAS
        ),
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": STOP_REASON, "stop_sequence": None},
            "usage": {"output_tokens": OUTPUT_TOKENS},
        },
        {"type": "message_stop"},
    ]


def error_body(error_type: str) -> dict:
    """An error in the error shape of the Claude API. Its text holds the marker."""
    return {
        "type": "error",
        "error": {"type": error_type, "message": f"An error text of {MARKER}."},
    }


@dataclass
class State:
    """What the stub kept, and what it answers next."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    requests: list[dict] = field(default_factory=list)
    # How the stub answers a Messages request. A control call changes it.
    mode: dict = field(default_factory=lambda: {"mode": "stream"})


class Handler(BaseHTTPRequestHandler):
    # HTTP/1.1, so the stream goes out in chunks, as it does from the API.
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:
        self._handle()

    def do_POST(self) -> None:
        self._handle()

    def _handle(self) -> None:
        body = self.rfile.read(int(self.headers.get("content-length", "0")))
        if self.path.startswith("/_stub/"):
            self._handle_control(body)
            return
        self._keep_request(body)
        state = self.server.state  # type: ignore[attr-defined]
        with state.lock:
            mode = dict(state.mode)
        if self.command != "POST" or self.path != "/v1/messages":
            self._send_error(404, "not_found_error")
        elif mode["mode"] == "error":
            self._send_error(mode["status"], mode["type"])
        elif mode["mode"] == "no-answer":
            # The server closes the socket when this method returns.
            self.close_connection = True
        else:
            self._send_stream(mode)

    def _keep_request(self, body: bytes) -> None:
        """Keep the request: its body, and the name of each header.

        The stub keeps the value of no header. `key_header` says whether a
        header that can carry a key was present.
        """
        text = body.decode(errors="replace")
        try:
            kept_body = json.loads(text) if text else None
        except ValueError:
            kept_body = text
        state = self.server.state  # type: ignore[attr-defined]
        with state.lock:
            state.requests.append(
                {
                    "method": self.command,
                    "path": self.path,
                    "body": kept_body,
                    "key_header": any(name in self.headers for name in KEY_HEADERS),
                    "header_names": sorted({name.lower() for name in self.headers}),
                }
            )

    def _handle_control(self, body: bytes) -> None:
        state = self.server.state  # type: ignore[attr-defined]
        if self.command == "GET" and self.path == "/_stub/requests":
            with state.lock:
                self._send_json(200, {"requests": list(state.requests)})
        elif self.command == "POST" and self.path == "/_stub/mode":
            with state.lock:
                state.mode = json.loads(body)
            self._send_json(200, {"ok": True})
        elif self.command == "POST" and self.path == "/_stub/reset":
            with state.lock:
                state.requests.clear()
                state.mode = {"mode": "stream"}
            self._send_json(200, {"ok": True})
        else:
            self._send_json(404, {"error": "no such control call"})

    def _send_error(self, status: int, error_type: str) -> None:
        """An error answer in the error shape of the Claude API."""
        body = {**error_body(error_type), "request_id": ID_HEADERS["request-id"]}
        self._send_json(status, body, ID_HEADERS)

    def _send_json(
        self, status: int, body: dict, headers: dict[str, str] | None = None
    ) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_stream(self, mode: dict) -> None:
        """Send the recorded stream, or the part of it that the mode allows.

        The mode `break` closes the connection after `after_events` events,
        with no last chunk. The mode `error-event` sends an `error` event
        after `after_events` events and then ends the body, as the API can.
        """
        self.send_response(200)
        for name, value in ID_HEADERS.items():
            self.send_header(name, value)
        self.send_header("content-type", "text/event-stream")
        self.send_header("cache-control", "no-cache")
        self.send_header("transfer-encoding", "chunked")
        self.end_headers()
        gap_s = self.server.gap_s  # type: ignore[attr-defined]
        stops_early = mode["mode"] in ("break", "error-event")
        text_deltas_sent = 0
        for sent, event in enumerate(recorded_events()):
            if stops_early and sent == mode["after_events"]:
                break
            if event["type"] == "content_block_delta":
                # A fixed gap between two text deltas.
                if text_deltas_sent:
                    time.sleep(gap_s)
                text_deltas_sent += 1
            self._send_event(event)
        if mode["mode"] == "break":
            # The server closes the socket when this method returns.
            self.close_connection = True
            return
        if mode["mode"] == "error-event":
            self._send_event(error_body(mode["type"]))
        self.wfile.write(b"0\r\n\r\n")

    def _send_event(self, event: dict) -> None:
        self._send_chunk(
            f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()
        )

    def _send_chunk(self, data: bytes) -> None:
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        self.wfile.flush()

    def log_message(self, format: str, *args: object) -> None:
        # The stub writes no log line.
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description="A stub of the Claude API.")
    parser.add_argument("--port", type=int, default=0, help="0 takes a free port")
    parser.add_argument(
        "--gap-ms", type=int, default=40, help="the gap between two text deltas"
    )
    arguments = parser.parse_args()

    server = ThreadingHTTPServer(("127.0.0.1", arguments.port), Handler)
    server.daemon_threads = True
    server.gap_s = arguments.gap_ms / 1000  # type: ignore[attr-defined]
    server.state = State()  # type: ignore[attr-defined]
    print(json.dumps({"port": server.server_address[1]}), flush=True)
    try:
        server.serve_forever(poll_interval=0.05)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
