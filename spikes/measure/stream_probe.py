"""One request of the stream measurement, and what the script records of it.

The script reads a stream as it arrives, so each event gets the time of its
arrival. It records the names and the numbers of the stream contract of the
M0-4 spec.

A line of the results file becomes a public file. So nothing of a response
goes into a line as it came. A number is recorded when it is a plain
number. A name is recorded when it is one of a fixed list, or when it has
the fixed form of its field. Anything else is recorded as `other`. The text
of an answer, an address and every other header are never recorded.
"""

import http.client
import json
import math
import re
import socket
import ssl
import time
import zlib
from collections.abc import Callable
from urllib.parse import urlsplit

from probe import (
    HELLO_PATHS,
    MAX_BODY_BYTES,
    hello_answer,
    kind_of_other_response,
    ms_since,
    read_body,
    seconds_left,
    upstream_ms,
)
from record import API_ERROR, CUT_SHORT, ERROR_EVENT, NO_KEY, PATH_1, STREAM

HELLO_ROUTE = "/hello"
TIMED_ROUTE = "/stream/timed"
CLAUDE_ROUTE = "/stream/claude"

# What the script records in place of a name that it does not know.
OTHER = "other"

# The media types and the content codings that the script records by name.
MEDIA_TYPES = frozenset(
    {"text/event-stream", "application/json", "text/html", "text/plain"}
)
CODINGS = frozenset({"identity", "gzip", "deflate", "br", "zstd", "compress"})
# The events of the stream contract.
EVENT_NAMES = frozenset({"tick", "delta", "end", "error"})
# The values of `client` in the `end` event: the two rungs of path 2.
CLIENTS = frozenset({"sdk", "fetch"})
# The stop reasons of the Messages API.
STOP_REASONS = frozenset(
    {
        "end_turn",
        "max_tokens",
        "stop_sequence",
        "tool_use",
        "pause_turn",
        "refusal",
        "model_context_window_exceeded",
    }
)
# The id of a Claude model, such as `claude-haiku-5-5`.
MODEL_ID = re.compile(r"claude-[a-z0-9-]{1,48}")
# An error type of the Claude API, such as `overloaded_error`, or the class
# name of an error, such as `APIConnectionError`. It has letters and `_`
# only, so it is no address, no id and no part of a key.
ERROR_TYPE = re.compile(
    r"(?:[a-z]{1,20}_){1,4}error|request_too_large"
    r"|[A-Z][A-Za-z]{0,40}(?:Error|Exception|Timeout)"
)
# A recorded number is not larger than this.
LARGEST_NUMBER = 2**53

# The start of a body that the script keeps, to name a body that is no stream.
KEPT_START_BYTES = 1024


def _number(value: object) -> int | float | None:
    """Give the value when it is a plain number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value if abs(value) <= LARGEST_NUMBER else None


def _one_of(known: frozenset[str]) -> Callable[[object], str | None]:
    """Make the check of a name that must be one of a fixed list."""

    def vet(value: object) -> str | None:
        if value is None:
            return None
        return value if isinstance(value, str) and value in known else OTHER

    return vet


def _of_form(form: re.Pattern[str]) -> Callable[[object], str | None]:
    """Make the check of a name that must have a fixed form."""

    def vet(value: object) -> str | None:
        if value is None:
            return None
        return value if isinstance(value, str) and form.fullmatch(value) else OTHER

    return vet


_event_name = _one_of(EVENT_NAMES)
_error_type = _of_form(ERROR_TYPE)

# The fields of the `end` event that the script records, for each route,
# each with its check.
END_FIELDS: dict[str, dict[str, Callable[[object], object]]] = {
    TIMED_ROUTE: {"ticks": _number},
    CLAUDE_ROUTE: {
        "stop_reason": _one_of(STOP_REASONS),
        "deltas": _number,
        "input_tokens": _number,
        "output_tokens": _number,
        "model": _of_form(MODEL_ID),
        "client": _one_of(CLIENTS),
    },
}


def _media_type(text: str | None) -> str | None:
    """Give the media type of a `Content-Type` header, with no parameter."""
    if text is None:
        return None
    value = text.split(";")[0].strip().lower()
    return value if value in MEDIA_TYPES else OTHER


def _codings(text: str | None) -> str | None:
    """Give the codings of a `Content-Encoding` header, in lower case."""
    if text is None:
        return None
    values = [value.strip().lower() for value in text.split(",")]
    if len(values) > 3 or not all(value in CODINGS for value in values):
        return OTHER
    return ", ".join(values)


def _json_object(text: str | bytes) -> dict:
    """Read a JSON object. Anything else gives an empty one."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


class _Events:
    """A reader of server-sent events that takes the body part by part."""

    def __init__(self) -> None:
        self._rest = b""
        self._name: str | None = None
        self._data: list[str] = []

    def feed(self, part: bytes) -> list[tuple[str, dict]]:
        """Give the name and the data of each event that this part completes."""
        *rows, self._rest = (self._rest + part).split(b"\n")
        found = []
        for raw in rows:
            row = raw.rstrip(b"\r").decode("utf-8", errors="replace")
            if not row:
                if self._name is not None or self._data:
                    name = self._name or "message"
                    found.append((name, _json_object("\n".join(self._data))))
                self._name, self._data = None, []
            elif not row.startswith(":"):
                field, _, value = row.partition(":")
                value = value.removeprefix(" ")
                if field == "event":
                    self._name = value
                elif field == "data":
                    self._data.append(value)
        return found


class _StreamBody:
    """The body of one answer with HTTP 200, read as it arrives.

    It writes what it finds into the record at once. A request that fails
    in the middle of the body then keeps the events that came before.
    """

    def __init__(self, record: dict, route: str, started: float, gzip: bool) -> None:
        self._record = record
        self._route = route
        self._started = started
        self._unpacker = zlib.decompressobj(wbits=zlib.MAX_WBITS | 16) if gzip else None
        self._events = _Events()
        self._first_at: float | None = None
        self._size = 0
        self.start = b""
        # The stream is at its end: an `end` event or an `error` event came.
        self.ended = False
        self.over_size = False
        if route == CLAUDE_ROUTE:
            record["text_chars"] = 0

    def _ms(self, moment: float, since: float) -> float:
        return round((moment - since) * 1000, 1)

    def read(
        self,
        response: http.client.HTTPResponse,
        sock: socket.socket,
        deadline: float,
    ) -> None:
        """Read until the end of the stream, of the body or of the time."""
        while not (self.ended or self.over_size or response.isclosed()):
            if time.monotonic() >= deadline:
                raise TimeoutError
            sock.settimeout(seconds_left(deadline))
            part = response.read1(65_536)
            arrived = time.monotonic()
            if not part:
                break
            self._take_part(part, arrived)

    def _take_part(self, part: bytes, arrived: float) -> None:
        room = MAX_BODY_BYTES - self._size
        if self._unpacker is not None:
            # The decoder gives what the bytes so far hold, so an event has
            # the time of the part that completed it.
            part = self._unpacker.decompress(part, room + 1)
        if len(part) > room:
            self.over_size = True
            part = part[:room]
        self._size += len(part)
        if len(self.start) < KEPT_START_BYTES:
            self.start += part[: KEPT_START_BYTES - len(self.start)]
        for name, data in self._events.feed(part):
            self._take_event(name, data, arrived)
            if self.ended:
                break

    def _take_event(self, name: str, data: dict, arrived: float) -> None:
        record = self._record
        if self._first_at is None:
            self._first_at = arrived
            record["first_event_ms"] = self._ms(arrived, self._started)
        record["events"].append(
            {
                "name": _event_name(name),
                "i": _number(data.get("i")),
                "unit_ms": _number(data.get("unit_ms")),
                "client_ms": self._ms(arrived, self._first_at),
            }
        )
        if name == "delta" and self._route == CLAUDE_ROUTE:
            # The script counts the characters and drops the text.
            text = data.get("text")
            if isinstance(text, str) and text:
                record["text_chars"] += len(text)
                if record["first_text_ms"] is None:
                    record["first_text_ms"] = self._ms(arrived, self._started)
        elif name == "end":
            record["end"] = {
                field: vet(data.get(field))
                for field, vet in END_FIELDS[self._route].items()
            }
            record["end_ms"] = self._ms(arrived, self._started)
            record["kind"] = STREAM
            self.ended = True
        elif name == "error":
            record["error_type"] = _error_type(data.get("type"))
            record["kind"] = ERROR_EVENT
            self.ended = True


def _record_stream(
    record: dict,
    route: str,
    started: float,
    response: http.client.HTTPResponse,
    sock: socket.socket,
    deadline: float,
) -> None:
    """Read an answer with HTTP 200 and name what it was."""
    coding = record["content_encoding"]
    if coding not in (None, "identity", "gzip"):
        # The script asks for gzip at most, and it can decode nothing else.
        record["kind"] = "other-encoding"
        return
    body = _StreamBody(record, route, started, gzip=coding == "gzip")
    decodes = True
    try:
        body.read(response, sock, deadline)
    except TimeoutError:
        raise
    except zlib.error:
        # The body is not the gzip that its header names.
        decodes = False
    except (OSError, http.client.HTTPException):
        # The connection broke in the middle of the body. The events that
        # came before decide what the answer was.
        pass
    if body.ended:
        return
    if not decodes:
        record["kind"] = "other-encoding"
    elif body.over_size:
        record["kind"] = "over-size"
    elif record["content_type"] == "text/event-stream" or record["events"]:
        # HTTP 200, and the stream ended with no `end` event and no `error`
        # event. A Worker that Cloudflare stops in a stream can look so.
        record["kind"] = CUT_SHORT
    else:
        record["kind"], _ = kind_of_other_response(200, body.start)


def _record_other(record: dict, status: int, body: bytes) -> None:
    """Name an answer with another status than 200."""
    answer = _json_object(body)
    error = answer.get("error")
    if status == 503 and error == NO_KEY:
        record["kind"] = NO_KEY
    elif status == 502 and error == API_ERROR:
        record["kind"] = API_ERROR
        record["error_type"] = _error_type(answer.get("type"))
        api_status = answer.get("status")
        if isinstance(api_status, int) and 100 <= api_status <= 599:
            record["api_status"] = api_status
    else:
        # Error 1102 and the other kinds are read as in M0-3.
        record["kind"], record["cf_error"] = kind_of_other_response(status, body)


# Reads the answer of one request into its record. It gets the response,
# the socket, the deadline of the request and the time of its start.
_Reader = Callable[[http.client.HTTPResponse, socket.socket, float, float], None]


def _get(
    address: str,
    route: str,
    headers: dict[str, str],
    timeout_s: float,
    record: dict,
    read_answer: _Reader,
) -> dict:
    """Send one `GET` and fill the record. Give the record.

    Each request opens a new connection, and the times start before the
    connection opens. No failure of the request leaves this function as an
    error: the script must run on.
    """
    target = urlsplit(address)
    connection_class = (
        http.client.HTTPSConnection
        if target.scheme == "https"
        else http.client.HTTPConnection
    )
    started = time.monotonic()
    deadline = started + timeout_s
    connection = None
    try:
        connection = connection_class(target.netloc, timeout=seconds_left(deadline))
        connection.request("GET", target.path.rstrip("/") + route, headers=headers)
        sock = connection.sock
        sock.settimeout(seconds_left(deadline))
        response = connection.getresponse()
        record["status"] = response.status
        record["first_response_ms"] = ms_since(started)
        record["content_type"] = _media_type(response.getheader("content-type"))
        record["content_encoding"] = _codings(response.getheader("content-encoding"))
        record["x_upstream_ms"] = upstream_ms(response.getheader("x-upstream-ms"))
        read_answer(response, sock, deadline, started)
    except TimeoutError:
        record["kind"] = "timeout"
    except ConnectionRefusedError:
        record["kind"] = "refused"
    except ssl.SSLError:
        record["kind"] = "tls-error"
    except (OSError, http.client.HTTPException):
        record["kind"] = "no-response"
    except (ValueError, ArithmeticError, RecursionError):
        # A response that the script cannot read must not end the run.
        record["kind"] = "unreadable"
    finally:
        if connection is not None:
            connection.close()
    record["request_ms"] = ms_since(started)
    return record


def ask_stream(address: str, route: str, gzip: bool, timeout_s: float) -> dict:
    """Send one `GET` to a stream route and give what the script records."""
    record: dict = {
        "status": None,
        "kind": "no-response",
        "cf_error": None,
        "content_type": None,
        "content_encoding": None,
        "x_upstream_ms": None,
        "first_response_ms": None,
        "first_event_ms": None,
        "request_ms": None,
        "events": [],
        "end": None,
        "end_ms": None,
        "error_type": None,
        "api_status": None,
        "first_text_ms": None,
        "text_chars": None,
    }

    def read_answer(
        response: http.client.HTTPResponse,
        sock: socket.socket,
        deadline: float,
        started: float,
    ) -> None:
        if response.status == 200:
            _record_stream(record, route, started, response, sock, deadline)
        else:
            _record_other(record, response.status, read_body(response, sock, deadline))

    headers = {
        "Accept": "text/event-stream",
        "Accept-Encoding": "gzip" if gzip else "identity",
    }
    return _get(address, route, headers, timeout_s, record, read_answer)


def ask_wake(address: str, timeout_s: float) -> dict:
    """Send the one `GET /hello` of the wake to path 1 and give its record.

    The hello answer is judged as in M0-3. Of its fields the script records
    two numbers only: `request_count` and `uptime_s`.
    """
    record: dict = {
        "status": None,
        "kind": "no-response",
        "hello": False,
        "cf_error": None,
        "content_type": None,
        "content_encoding": None,
        "x_upstream_ms": None,
        "first_response_ms": None,
        "request_ms": None,
        "request_count": None,
        "uptime_s": None,
    }

    def read_answer(
        response: http.client.HTTPResponse,
        sock: socket.socket,
        deadline: float,
        started: float,
    ) -> None:
        body = read_body(response, sock, deadline)
        answer = hello_answer(response.status, body, HELLO_PATHS[PATH_1])
        if answer is None:
            record["kind"], record["cf_error"] = kind_of_other_response(
                response.status, body
            )
            return
        record["kind"] = "hello"
        record["hello"] = True
        record["request_count"] = _number(answer["request_count"])
        record["uptime_s"] = _number(answer["uptime_s"])

    headers = {"Accept": "application/json"}
    return _get(address, HELLO_ROUTE, headers, timeout_s, record, read_answer)
