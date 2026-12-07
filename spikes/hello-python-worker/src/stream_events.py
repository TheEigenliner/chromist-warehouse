"""The events of the stream contract, and the timed stream. M0-4 spike.

The timed stream has a fixed rhythm and makes no call to the Claude API,
so the buffering verdict does not depend on the speed of the model.

Nothing here runs at import time: the clock is read inside a request only.
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator

TICKS = 20
TICK_GAP_S = 0.25


def sse_event(name: str, data: dict) -> bytes:
    """One server-sent event, with its data as JSON on one line."""
    return f"event: {name}\ndata: {json.dumps(data)}\n\n".encode()


async def timed_stream() -> AsyncIterator[bytes]:
    """Give 20 `tick` events, one every 250 ms, and then one `end` event."""
    first_at = time.monotonic()
    for i in range(1, TICKS + 1):
        # Each tick has its own due time, so a late tick delays no later one.
        due_at = first_at + (i - 1) * TICK_GAP_S
        await asyncio.sleep(max(0.0, due_at - time.monotonic()))
        unit_ms = round((time.monotonic() - first_at) * 1000) if i > 1 else 0
        yield sse_event("tick", {"i": i, "unit_ms": unit_ms})
    yield sse_event("end", {"ticks": TICKS})
