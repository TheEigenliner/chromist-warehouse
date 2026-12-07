"""A reader of server-sent events over HTTP, for the checks of the spike.

It sends one request and reads the answer line by line, so each event gets
the time at which it arrived. It uses the standard library only.
"""

import http.client
import json
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit


@dataclass
class Event:
    name: str
    data: dict
    # The seconds from the start of the request to the arrival of the event.
    at_s: float


@dataclass
class Answer:
    status: int
    # The names are in lower case.
    headers: list[tuple[str, str]]
    raw_body: bytes = b""
    events: list[Event] = field(default_factory=list)
    # False when the connection ended before the body was complete.
    complete: bool = True

    def header(self, name: str) -> str | None:
        for header_name, value in self.headers:
            if header_name == name.lower():
                return value
        return None

    def names(self) -> list[str]:
        return [event.name for event in self.events]

    def named(self, name: str) -> list[Event]:
        return [event for event in self.events if event.name == name]

    def json(self) -> object:
        return json.loads(self.raw_body)


def request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    timeout_s: float = 30.0,
) -> Answer:
    """Send one request and read the whole answer, event by event."""
    parts = urlsplit(url)
    target = parts.path + (f"?{parts.query}" if parts.query else "")
    connection = http.client.HTTPConnection(parts.netloc, timeout=timeout_s)
    started = time.monotonic()
    try:
        connection.request(method, target, body=body, headers=headers or {})
        response = connection.getresponse()
        answer = Answer(
            response.status,
            [(name.lower(), value) for name, value in response.getheaders()],
        )
        event_name: str | None = None
        try:
            while line := response.readline():
                answer.raw_body += line
                text = line.decode().rstrip("\r\n")
                if text.startswith("event:"):
                    event_name = text.removeprefix("event:").strip()
                elif text.startswith("data:") and event_name is not None:
                    data = json.loads(text.removeprefix("data:"))
                    answer.events.append(
                        Event(event_name, data, time.monotonic() - started)
                    )
                    event_name = None
        except (http.client.IncompleteRead, ConnectionError):
            answer.complete = False
        # `readline` gives an empty line when the connection ends early, and
        # raises nothing. The response still knows that a part is missing. A
        # chunked body is complete only after its last chunk, and the
        # response then has no chunk left to count. A body with a length is
        # complete when no byte of it is left.
        if response.chunked:
            if response.chunk_left is not None:
                answer.complete = False
        elif response.length:
            answer.complete = False
        return answer
    finally:
        connection.close()
