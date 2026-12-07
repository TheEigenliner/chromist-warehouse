"""The one request to the Claude API, and the reading of the key. M0-4 spike.

High-risk code (Money and Privacy): the owner reads this file before the
merge. It holds the whole request, and it is the only place of the service
that reads the key.

The request is fixed. This module takes nothing from a caller, so no caller
can change the prompt, the model or the token cap.
"""

import os
import time
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack

from stream_events import sse_event

# The one request (M0-4 spec, section 5). It has no system prompt, no tool
# and no sampling parameter.
MODEL = "claude-haiku-5-5"
MAX_TOKENS = 400
PROMPT = "Count from 1 to 60 in words, one number on each line."

# The two settings of the service. Both come from the environment of the
# process, and from nowhere else. A deployed unit has no base address, so
# it calls the real API.
KEY_SETTING = "ANTHROPIC_API_KEY"
BASE_URL_SETTING = "ANTHROPIC_BASE_URL"


def _remove_every_other_sdk_setting() -> None:
    """Take every other `ANTHROPIC_` variable out of the environment.

    The Anthropic SDK reads more variables than the two settings. One adds
    headers to each request, and a header can turn on a beta feature. One
    turns on a debug log that holds the response headers of the API, with
    the ids of the request and of the workspace. Others name another
    credential. With none of them, only the two settings reach the SDK.
    """
    for name in list(os.environ):
        if name.startswith("ANTHROPIC_") and name not in (KEY_SETTING, BASE_URL_SETTING):
            del os.environ[name]


# This runs when the service starts, before the first import of the SDK:
# the SDK reads its log setting at import time.
_remove_every_other_sdk_setting()


class NoKey(Exception):
    """The service has no key. It then makes no call."""


class CallFailed(Exception):
    """The one call failed before the stream began."""

    def __init__(self, error_type: str, status: int | None) -> None:
        super().__init__(error_type)
        self.error_type = error_type
        # The HTTP status of the API, or `None` when the API gave no answer.
        self.status = status


def _error_type(error: Exception) -> str:
    """The error type that the Claude API names, or else the SDK's name.

    Nothing else of an error goes to a caller: no message and no id.
    """
    import anthropic

    if isinstance(error, anthropic.APIStatusError) and error.type:
        return error.type
    return type(error).__name__


async def open_claude_stream() -> AsyncIterator[bytes]:
    """Make the one request, and give the events of the stream contract.

    It raises `NoKey` before any call when the service has no key. It
    raises `CallFailed` when the call fails before the stream begins.
    """
    api_key = os.environ.get(KEY_SETTING)
    base_url = os.environ.get(BASE_URL_SETTING) or None
    if not api_key:
        raise NoKey

    # A late import: a failed import of the SDK must not stop `/hello`. It
    # also keeps the import after the removal of the other settings above.
    import anthropic

    stack = AsyncExitStack()
    # An explicit key: the SDK then reads no other credential.
    # `max_retries=0`: a failure is one recorded failure, with no second call.
    # `open_telemetry=False`: the SDK makes no trace of the call.
    try:
        client = await stack.enter_async_context(
            anthropic.AsyncAnthropic(
                api_key=api_key,
                base_url=base_url,
                max_retries=0,
                open_telemetry=False,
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
            "client": "sdk",
        },
    )
