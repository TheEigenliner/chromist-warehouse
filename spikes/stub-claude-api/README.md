# The stub API

Test code of slice M0-4. It is throwaway code. The spec is [M0-4. Worker streams one answer](../../docs/specs/m0-4-worker-streams-one-answer.md).

The stub stands at the base address of the Claude API in every local check. It answers the Messages request with one recorded stream of server-sent events, and it keeps every request that it gets. So no local check calls the real API, and no local check needs a key.

The stub depends on no unit, and it uses the standard library only. The checks of each unit and of the measurement script use the same stub.

## Run it

```bash
python3 stub_api.py --port 0
```

The stub binds to the loopback address. It prints one line when it listens: `{"port": <the port>}`. With `--port 0` it takes a free port. `--gap-ms` sets the gap between two text deltas, and the default is 40 ms.

A unit gets the address `http://127.0.0.1:<port>` as its base address of the Claude API.

## What it answers

`POST /v1/messages` gets HTTP 200 with the recorded stream, in the event order of the [streaming page](https://platform.claude.com/docs/en/build-with-claude/streaming) of the Claude API (read on 2026-12-07):

1. `message_start`, with the model `claude-haiku-5-5` and 24 input tokens.
2. `content_block_start`.
3. One `ping`.
4. 20 `content_block_delta` events with a fixed gap between them. Their text is the count from "one" to "sixty", three lines in each delta.
5. `content_block_stop`.
6. `message_delta`, with the stop reason `end_turn` and 187 output tokens.
7. `message_stop`.

The stub does not judge the request: it gives the same stream for any body. A check reads the kept request to judge it.

Every answer to a request carries three response headers that look like the ids of the Claude API: `request-id`, `anthropic-organization-id` and `anthropic-workspace-id`. Each value holds the marker `STUBMARK`. The id of the message holds the marker too, and so do the id and the text of an error. A check then proves that a unit relays nothing of the answer: the marker is in no response of the unit.

A request to another path, or with another method, gets HTTP 404, and the stub keeps it too.

## The control calls

A check controls the stub over HTTP, under `/_stub/`. The stub does not keep a control call.

| Call | Effect |
|---|---|
| `GET /_stub/requests` | Gives `{"requests": [...]}`: every request that the stub got, in order |
| `POST /_stub/mode` with `{"mode": "error", "status": 529, "type": "overloaded_error"}` | Each Messages request now gets this error status, in the error shape of the Claude API |
| `POST /_stub/mode` with `{"mode": "break", "after_events": 6}` | The stub closes the connection after this number of events, with no last chunk |
| `POST /_stub/mode` with `{"mode": "error-event", "after_events": 5, "type": "overloaded_error"}` | The stub sends an `error` event after this number of events, and then ends the body |
| `POST /_stub/mode` with `{"mode": "no-answer"}` | The stub closes the connection of each Messages request, with no answer |
| `POST /_stub/mode` with `{"mode": "stream"}` | The recorded stream again |
| `POST /_stub/reset` | The stub forgets every request and gives the recorded stream again |

A kept request has five fields: `method`, `path`, `body`, `key_header` and `header_names`. `body` is the parsed JSON of the body. `key_header` says whether the request had an `x-api-key` header or an `authorization` header. `header_names` holds the name of each header, in lower case and in order of the alphabet. The stub never keeps the value of a header.

## The helpers for a check in Python

| File | What it gives |
|---|---|
| `stub_client.py` | `running_stub()` starts the stub as a process and gives a handle with the control calls |
| `sse_reader.py` | `request()` sends one request and reads the events of the answer, each with its arrival time |

A unit adds this folder to the `pythonpath` of its pytest settings. The helpers are test code, and no unit imports them.

## Run the checks

The command runs in this folder. It needs `uv`.

```bash
uv run pytest
```
