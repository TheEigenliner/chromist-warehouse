# The hello service of path 1 (Render)

Spike code of the slices M0-3 and M0-4. It is throwaway code. The specs are [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md) and [M0-4. Worker streams one answer](../../docs/specs/m0-4-worker-streams-one-answer.md).

The service answers `GET /hello` with the hello contract of the M0-3 spec. It loads FastAPI, the Anthropic SDK and psycopg 3 when it starts, and it never calls psycopg.

Since M0-4 it also answers two stream routes, with the stream contract of the M0-4 spec:

- `GET /stream/timed` gives 20 `tick` events, one every 250 ms, and one `end` event. It needs no key, and it makes no request to another host.
- `GET /stream/claude` makes one fixed request to the Claude API and relays each text delta as a `delta` event. An `end` event follows with the stop reason, the number of deltas, the token usage, the model and `client`: `sdk`.

## The Claude stream

| File | What it holds |
|---|---|
| `claude_stream.py` | The one request to the Claude API, and the reading of the key. It is the high-risk code of the service |
| `stream_events.py` | The form of an event, and the timed stream |
| `main.py` | The routes, and the answers before a stream |

The request is fixed in `claude_stream.py`: the model `claude-haiku-5-5`, `max_tokens` 500, thinking `disabled`, one message, streaming on, and no retry. The two stream routes read no query string, no body and no header of a request. A query string that is not empty gets HTTP 404.

The service reads two settings from the environment of its process, and from nowhere else:

| Setting | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | The key. With no key, or with an empty key, `GET /stream/claude` answers HTTP 503 with `{"error": "no-key"}` and makes no call |
| `ANTHROPIC_BASE_URL` | Optional. The base address of the Claude API, for a local run against the stub API. A deployed service never has it: with this setting the service sends the key to that address |

The service reads no `.env` file. No tracked config holds a key or the base address.

The Anthropic SDK reads more environment variables than these two. One of them adds headers to each request, and one turns on a debug log. So when the service starts, it takes every other variable that starts with `ANTHROPIC_` out of its environment, and it turns the tracing of the SDK off. Only the two settings then reach the SDK. The HTTP client of the SDK still reads the proxy variables of the host, such as `HTTPS_PROXY`.

The SDK of the lock file sends the key in the `authorization` header, and it sends no `x-api-key` header.

A failure before the stream gets HTTP 502 with `{"error": "api-error", "type": ..., "status": ...}`. `type` is the error type that the Claude API names, and `status` is its HTTP status. When the API gives no answer, `type` is the name that the SDK gives the error, and `status` is `null`. A failure inside the stream gets one `error` event with `type`, and no `end` event follows.

No answer carries a response header or an id of the Claude API. The service writes no log line of its own, and the debug log of the SDK stays off, because `ANTHROPIC_LOG` is one of the removed variables. The log of Uvicorn has one line for each request, with the address of the caller, the request line and the status.

When FastAPI cannot be imported, the service answers `/hello` only, and both stream routes get HTTP 404.

## Run it on the laptop

The commands run in this folder. They need `uv`.

```bash
uv sync --locked
PORT=8000 HELLO_BIND_HOST=127.0.0.1 uv run python main.py
curl http://127.0.0.1:8000/hello
```

`rss_bytes` is `null` on macOS, because macOS has no `/proc/self/statm`. On Linux it is the current resident memory of the process.

The timed stream needs no setting:

```bash
curl -N http://127.0.0.1:8000/stream/timed
```

The Claude stream runs against the [stub API](../stub-claude-api/README.md) on the laptop. Start the stub in a second terminal, and read the port that it prints:

```bash
python3 ../stub-claude-api/stub_api.py --port 0
```

Then start the service with the address of the stub and a stub key. The stub key is plain text and not a secret. Both values live in the command only:

```bash
ANTHROPIC_BASE_URL=http://127.0.0.1:<port> ANTHROPIC_API_KEY=stub-key-that-is-not-a-secret PORT=8000 HELLO_BIND_HOST=127.0.0.1 uv run python main.py
curl -N http://127.0.0.1:8000/stream/claude
```

Never start the service on the laptop with a real key.

## Run the checks

```bash
uv run pytest
```

The checks start the service as a real process and call it over HTTP. The checks of the memory reader take the path of the `statm` file and the page size, so they do not depend on the operating system.

The checks of the stream routes start the stub API as a second process. They put the address of the stub and the stub key into the environment of the service process only. They first take every `ANTHROPIC_` variable of the shell out of the test process, so no real key reaches the service or the stub. No check calls the real API.

## The values for the Render form

M0-4 changes no value of this table. The owner places `ANTHROPIC_API_KEY` on the Environment page of the service, in a later step of the slice. `ANTHROPIC_BASE_URL` is never set there.

| Field | Value |
|---|---|
| Root directory | `spikes/hello-render` |
| Build command | `uv sync --locked --no-dev` |
| Start command | `.venv/bin/python main.py` |
| Health check path | Leave it empty |

- Render adds `uv` to the runtime when the root directory holds a `uv.lock` file ([uv version](https://render.com/docs/uv-version), read on 2026-12-05).
- Render gives the port in `PORT`, and the service binds to `0.0.0.0` ([web services](https://render.com/docs/web-services), read on 2026-12-05).
- The Python version is pinned in `.python-version`, and `uv` reads that file. Render's page names a `.python-version` file at the root of the repository only ([Python version](https://render.com/docs/python-version), read on 2026-12-05). The `python` field of the hello answer shows which version runs.
- A health check on `/hello` would add to `request_count`. No cold run of the measurement would then be valid.
- Render's pages give no build command and no start command for a `uv` project. The two commands above were run on the laptop, in a clean copy of this folder. The first deploy confirms them on Render.
