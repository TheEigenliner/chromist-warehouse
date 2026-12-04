"""One `GET /hello`, and what the script records of the response.

The script records the status, the two times, `x-upstream-ms` and five
fields of the hello answer. It records no other response header and no
part of another body: an error page can hold an address of the caller.
"""

import http.client
import json
import math
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

from record import ERROR_1102, PATH_1, PATH_2

# The value of `path` in the hello answer of each path of the spike.
HELLO_PATHS = {PATH_1: "render", PATH_2: "python-worker"}

# The fields of the hello answer that the script records.
RECORDED_HELLO_FIELDS = (
    "instance_id",
    "request_count",
    "uptime_s",
    "rss_bytes",
    "imports",
)

# A hello answer is a few hundred bytes. A larger body is cut here.
MAX_BODY_BYTES = 1_000_000


def _ms_since(started: float) -> float:
    return round((time.monotonic() - started) * 1000, 1)


def _seconds_left(deadline: float) -> float:
    return max(deadline - time.monotonic(), 0.001)


def _upstream_ms(text: str | None) -> int | float | None:
    """Read the value of `x-upstream-ms`. Anything but a number gives `None`."""
    try:
        value = float(text) if text is not None else None
    except ValueError:
        return None
    if value is None or not math.isfinite(value):
        return None
    return int(value) if value.is_integer() else value


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _hello_answer(status: int, body: bytes, hello_path: str) -> dict | None:
    """Give the body when the response is a hello answer of this path."""
    if status != 200:
        return None
    try:
        answer = json.loads(body)
    except ValueError:
        return None
    if not isinstance(answer, dict):
        return None
    rss = answer.get("rss_bytes", "")
    imports = answer.get("imports")
    is_hello = (
        answer.get("path") == hello_path
        and isinstance(answer.get("instance_id"), str)
        and isinstance(answer.get("request_count"), int)
        and not isinstance(answer.get("request_count"), bool)
        and _is_number(answer.get("uptime_s"))
        and (rss is None or (isinstance(rss, int) and not isinstance(rss, bool)))
        and isinstance(imports, dict)
        and all(isinstance(entry, str) for entry in imports.values())
        and isinstance(answer.get("python"), str)
    )
    return answer if is_hello else None


# The forms in which Cloudflare names the code of its own error. Its page
# on error responses gives the JSON form. No page gives the two text forms,
# so the script reads the three forms that are known.
CLOUDFLARE_CODE_PATTERNS = (
    re.compile(r"error code:\s*(\d{3,4})\b", re.IGNORECASE),
    re.compile(r"cf-error-code[^0-9]{1,40}(\d{3,4})\b"),
    re.compile(r"\bError\s+(1\d{3})\b"),
)


def _cloudflare_error(body: bytes) -> int | None:
    """Give the code of an error of Cloudflare, when the body names one."""
    try:
        answer = json.loads(body)
    except ValueError:
        answer = None
    if isinstance(answer, dict) and answer.get("cloudflare_error") is True:
        code = answer.get("error_code")
        return code if isinstance(code, int) and not isinstance(code, bool) else None
    text = body.decode("utf-8", errors="replace")
    for pattern in CLOUDFLARE_CODE_PATTERNS:
        found = pattern.search(text)
        if found:
            return int(found.group(1))
    return None


def _kind_of_other_response(status: int, body: bytes) -> tuple[str, int | None]:
    """Name a response that is not a hello answer. Give the Cloudflare code."""
    # A code of Cloudflare counts only on an error status.
    cf_error = _cloudflare_error(body) if status >= 400 else None
    if cf_error == ERROR_1102:
        return "error-1102", cf_error
    if cf_error is not None:
        return "cloudflare-error", cf_error
    if status >= 400:
        return "error-status", None
    if body.lstrip()[:1] == b"<":
        return "html-page", None
    return "other-body", None


def _read_body(
    response: http.client.HTTPResponse, sock: socket.socket, deadline: float
) -> bytes:
    """Read the body, and stop at the deadline of the whole request."""
    chunks: list[bytes] = []
    size = 0
    # The response closes itself, and then the socket, at the end of the body.
    while size < MAX_BODY_BYTES and not response.isclosed():
        if time.monotonic() >= deadline:
            raise TimeoutError
        sock.settimeout(_seconds_left(deadline))
        chunk = response.read1(65_536)
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    return b"".join(chunks)


def ask(address: str, path: str, timeout_s: float) -> dict:
    """Send one `GET /hello` to a path and give what the script records.

    Each request opens a new connection, as the first request of a customer
    does. The times start before the connection opens. No failure of the
    request leaves this function as an error: the script must run on.
    """
    record: dict = {
        "status": None,
        "kind": "no-response",
        "hello": False,
        "cf_error": None,
        "first_response_ms": None,
        "request_ms": None,
        "x_upstream_ms": None,
        **{name: None for name in RECORDED_HELLO_FIELDS},
    }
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
        connection = connection_class(target.netloc, timeout=_seconds_left(deadline))
        connection.request(
            "GET",
            target.path.rstrip("/") + "/hello",
            headers={"Accept": "application/json"},
        )
        # The socket stays open under the response. The deadline of the
        # whole request holds for the connect and for the body. A server
        # that sends its headers very slowly can still pass it.
        sock = connection.sock
        sock.settimeout(_seconds_left(deadline))
        response = connection.getresponse()
        record["status"] = response.status
        record["first_response_ms"] = _ms_since(started)
        record["x_upstream_ms"] = _upstream_ms(response.getheader("x-upstream-ms"))
        body = _read_body(response, sock, deadline)
        answer = _hello_answer(response.status, body, HELLO_PATHS[path])
        if answer is not None:
            record["kind"] = "hello"
            record["hello"] = True
            for name in RECORDED_HELLO_FIELDS:
                record[name] = answer[name]
        else:
            record["kind"], record["cf_error"] = _kind_of_other_response(
                response.status, body
            )
    except TimeoutError:
        record["kind"] = "timeout"
    except ConnectionRefusedError:
        record["kind"] = "refused"
    except ssl.SSLError:
        record["kind"] = "tls-error"
    except (OSError, http.client.HTTPException):
        record["kind"] = "no-response"
    finally:
        if connection is not None:
            connection.close()
    record["request_ms"] = _ms_since(started)
    return record
