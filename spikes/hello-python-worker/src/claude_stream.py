"""The one request to the Claude API, and the reading of the key. M0-4 spike.

High-risk code (Money and Privacy): the owner reads this file before the
merge. It holds the whole request, and it is the only place of the Worker
that reads the key.

The request is fixed. This module takes the environment bindings of the
Worker and nothing of a request, so no caller can change the prompt, the
model or the token cap.

Rung 1 of the ladder of path 2: the Anthropic SDK makes the call. On a
Python Worker the SDK sends its request with the `fetch` of the runtime.

Nothing here runs at import time. Cloudflare takes a snapshot of the memory
at deploy time, so no client of the SDK and no value of an instance is made
at the top level.
"""

import logging
import os
import time
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack

from stream_events import sse_event

# The one request (M0-4 spec, section 5). It has no system prompt, no tool
# and no sampling parameter.
MODEL = "claude-haiku-5-5"
MAX_TOKENS = 300
PROMPT = "Count from 1 to 60 in words, one number on each line."

# The two settings of the Worker. Both are environment bindings, and they
# come from nowhere else. The key is a Worker secret. A deployed Worker has
# no base address, so it calls the real API. No tracked config holds either.
KEY_SETTING = "ANTHROPIC_API_KEY"
BASE_URL_SETTING = "ANTHROPIC_BASE_URL"

# The rung of the ladder of path 2. The `end` event names it.
CLIENT = "sdk"


class NoKey(Exception):
    """The Worker has no key. It then makes no call."""


class CallFailed(Exception):
    """The one call failed before the stream began."""

    def __init__(self, error_type: str, status: int | None) -> None:
        super().__init__(error_type)
        self.error_type = error_type
        # The HTTP status of the API, or `None` when the API gave no answer.
        self.status = status


def _setting(env, name: str) -> str | None:
    """One setting of the Worker, from its environment bindings.

    A binding that does not exist, or that is empty, gives `None`.
    """
    value = getattr(env, name, None)
    return value if isinstance(value, str) and value else None


def _leave_the_sdk_no_other_setting() -> None:
    """Close the process environment and the debug log to the SDK.

    The Anthropic SDK reads more than it is given. It reads variables of the
    process environment: one adds headers to each request, others name
    another credential or another base address, and one turns on a debug log
    with the response headers of the API. The Worker hands its two settings
    to the SDK itself, so the SDK needs no variable.

    In the local runtime the process environment of a Python Worker holds no
    binding, so this function changes nothing there, and no local check can
    make it act. No page says the same of a deployed Worker.
    """
    for name in [name for name in os.environ if name.startswith("ANTHROPIC_")]:
        del os.environ[name]
    # The SDK reads its log setting when it is imported, and the Worker
    # imports it before the first request.
    for logger_name in ("anthropic", "httpx2"):
        logging.getLogger(logger_name).setLevel(logging.WARNING)


def _error_type(error: Exception) -> str:
    """The error type that the Claude API names, or else the SDK's name.

    Nothing else of an error goes to a caller: no message and no id.
    """
    import anthropic

    if isinstance(error, anthropic.APIStatusError) and error.type:
        return error.type
    return type(error).__name__


async def open_claude_stream(env) -> AsyncIterator[bytes]:
    """Make the one request, and give the events of the stream contract.

    `env` holds the environment bindings of the Worker. It raises `NoKey`
    before any call when the Worker has no key. It raises `CallFailed` when
    the call fails before the stream begins.
    """
    api_key = _setting(env, KEY_SETTING)
    base_url = _setting(env, BASE_URL_SETTING)
    if not api_key:
        raise NoKey
    _leave_the_sdk_no_other_setting()

    # Late imports: a failed import of the SDK must not stop `/hello`.
    import anthropic

    from sdk_transport import BytesTransport

    stack = AsyncExitStack()
    # An explicit key: the SDK then reads no other credential.
    # `max_retries=0`: a failure is one recorded failure, with no second call.
    # `open_telemetry=False`: the SDK makes no trace of the call.
    # `http_client`: the HTTP client of the SDK, with one change. Its
    # transport gives a response body in `bytes` (see `sdk_transport.py`).
    try:
        client = await stack.enter_async_context(
            anthropic.AsyncAnthropic(
                api_key=api_key,
                base_url=base_url,
                max_retries=0,
                open_telemetry=False,
                http_client=anthropic.DefaultAsyncHttpxClient(
                    transport=BytesTransport()
                ),
            )
        )
        # The request goes out here, and the status of the API comes back.
        stream = await stack.enter_async_context(
            client.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                thinking={"type": "disabled"},
                messages=[{"role": "user", "content": PROMPT}],
            )
        )
    except BaseException as error:
        await stack.aclose()
        if isinstance(error, anthropic.APIStatusError):
            raise CallFailed(_error_type(error), error.status_code) from None
        if isinstance(error, anthropic.APIError):
            # The API gave no answer: a failed connection or a timeout.
            raise CallFailed(_error_type(error), None) from None
        raise
    return _relay(stream, stack)


async def _relay(stream, stack: AsyncExitStack) -> AsyncIterator[bytes]:
    """Relay each text delta as it arrives, and then the `end` event.

    Only the text, the stop reason, the usage and the model go to the
    caller. No header and no id of the API's answer goes out.

    When the stream of the API fails, one `error` event goes out with the
    type of the error, and no `end` event follows.
    """
    deltas = 0
    first_at = 0.0
    try:
        async with stack:
            async for text in stream.text_stream:
                now = time.monotonic()
                if deltas == 0:
                    first_at = now
                deltas += 1
                unit_ms = round((now - first_at) * 1000)
                yield sse_event(
                    "delta", {"i": deltas, "unit_ms": unit_ms, "text": text}
                )
            message = await stream.get_final_message()
    except Exception as error:
        # The status of this answer has gone out, so the failure is an event.
        yield sse_event("error", {"type": _error_type(error)})
        return
    yield sse_event(
        "end",
        {
            "stop_reason": message.stop_reason,
            "deltas": deltas,
            "input_tokens": message.usage.input_tokens,
            "output_tokens": message.usage.output_tokens,
            "model": message.model,
            "client": CLIENT,
        },
    )
