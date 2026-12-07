# The hello service of path 2 (a Python Worker)

Spike code of the slices M0-3 and M0-4. It is throwaway code. The specs are [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md) and [M0-4. Worker streams one answer](../../docs/specs/m0-4-worker-streams-one-answer.md).

The Worker answers `GET /hello` with the hello contract of the M0-3 spec, and `path` is `python-worker`. It loads FastAPI and the Anthropic SDK. It imports no Postgres driver.

Since M0-4 it also answers two stream routes, with the stream contract of the M0-4 spec:

- `GET /stream/timed` gives 20 `tick` events, one every 250 ms, and one `end` event. It needs no key, and it makes no request to another host.
- `GET /stream/claude` makes one fixed request to the Claude API and relays each text delta as a `delta` event. An `end` event follows with the stop reason, the number of deltas, the token usage, the model and `client`: `sdk`.

## The Claude stream

`src/claude_stream.py` is the high-risk code of the Worker: it holds the one request to the Claude API and the reading of the key. `src/sdk_transport.py` is on the path of that request, because it holds the HTTP transport that the SDK gets. The table of [the files](#the-files) names the rest.

The request is fixed in `src/claude_stream.py`: the model `claude-haiku-5-5`, `max_tokens` 500, thinking `disabled`, one message, streaming on, and no retry. The two stream routes read no query string, no body and no header of a request. A query string that is not empty gets HTTP 404.

**The rung of the ladder.** The Worker is on rung 1 of the ladder of the spec: the async client of the Anthropic SDK makes the call, with its streaming call. The `end` event says `client`: `sdk`. The Worker has no second rung in its code.

**The transport.** On a Python Worker the SDK sends its request with `httpx2`, and `httpx2` uses the `fetch` of the Workers runtime through the package `httpx2-jsfetch`. Version 1.0 of that package gives each part of a response body as a `memoryview`. The stream reader of the SDK needs `bytes`, and with a `memoryview` it stops at the first event with an `AttributeError`. So the Worker gives the SDK an HTTP client with one change, through the `http_client` option of the SDK. Its transport gives each part of a body as `bytes`. It changes nothing of a request.

The Worker reads two settings from its environment bindings, and from nowhere else:

| Setting | Meaning |
|---|---|
| `ANTHROPIC_API_KEY` | The key. On Cloudflare it is a Worker secret. With no key, or with an empty key, `GET /stream/claude` answers HTTP 503 with `{"error": "no-key"}` and makes no call |
| `ANTHROPIC_BASE_URL` | Optional. The base address of the Claude API, for a local run against the stub API. A deployed Worker never has it: with this setting the Worker sends the key to that address |

`wrangler.jsonc` holds neither setting. The Worker reads no `.dev.vars` file, and this folder holds none.

The Anthropic SDK reads more variables of the process environment than these two. One of them adds headers to each request, and one turns on a debug log. In the local runtime the process environment of a Python Worker holds no binding and no variable of the tool, so none of them reaches the SDK. The Worker also takes every variable that starts with `ANTHROPIC_` out of its process environment before the call, and it sets the log level of the SDK back. No local check can make that step act. It is there because no page says what the process environment of a deployed Worker holds.

The request that the Claude API gets has the key in the `authorization` header, and it has no `x-api-key` header. The `fetch` of the runtime sends no `user-agent` header, and it adds a `cf-worker` header.

A failure before the stream gets HTTP 502 with `{"error": "api-error", "type": ..., "status": ...}`. `type` is the error type that the Claude API names, and `status` is its HTTP status. When the API gives no answer, `type` is the name that the SDK gives the error, and `status` is `null`. A failure inside the stream gets one `error` event with `type`, and no `end` event follows.

No answer carries a response header or an id of the Claude API. The Worker writes no log line of its own, and the debug log of the SDK stays off. The local tool writes one line for each request, with the request line and the status.

When FastAPI cannot be imported, the Worker answers `/hello` only, and both stream routes get HTTP 404.

## Workers Logs

`wrangler.jsonc` turns the observability setting on, with invocation logs for every invocation. The CPU reading of M0-4 needs them: an invocation log holds the CPU time of the invocation. The setting takes effect with the next deploy.

## What differs from path 1

- **The start of an instance.** Cloudflare runs the top level of `src/main.py` once, at deploy time, and keeps a snapshot of the memory ([how Python Workers work](https://developers.cloudflare.com/workers/languages/python/how-python-workers-work/), read on 2026-12-06). The runtime gives no randomness at the top level: `uuid.uuid4()` there stops the Worker with an `OSError`. The clock at the top level reads zero. So the Worker makes `instance_id` and the start time at the first request of an isolate. `uptime_s` is the time since that first request. For the same reason the Worker makes the client of the SDK inside a call of the Claude stream, and never at the top level.
- **`rss_bytes` is `null`.** A Python Worker cannot read its resident memory.
- **The Python version.** The Worker runs on Pyodide. The `compatibility_date` in `wrangler.jsonc` chooses the version, and the `python` field of the hello answer shows it.
- **The server.** The ASGI server of the Workers runtime stands where Uvicorn stands on path 1.

## The tools and their lock files

| Tool | Listed in | Lock file |
|---|---|---|
| `pywrangler` (from `workers-py`), the deploy tool of a Python Worker | `pyproject.toml`, group `dev` | `uv.lock` |
| `uv` 0.13.4 or later, which `pywrangler` needs | `pyproject.toml`, group `dev` | `uv.lock` |
| `wrangler`, which `pywrangler` starts through `npx` | `package.json` | `package-lock.json` |
| `workers-runtime-sdk`, which holds the `workers` module of `src/main.py` | `pyproject.toml`, group `dev` | `uv.lock` and `pylock.toml` |
| FastAPI and the Anthropic SDK, as `pywrangler` bundles them for Pyodide | `pyproject.toml` | `pylock.toml` |

`pywrangler sync` writes `pylock.toml` when the file does not exist. Later runs keep its versions. `pywrangler sync --upgrade` makes it again.

`pywrangler` writes two folders beside `pyproject.toml`: `python_modules/` for the bundled libraries, and `.venv-workers/`. wrangler writes `.wrangler/`. The `.gitignore` of the repository lists all three.

## Run it on the laptop

The commands run in this folder. They need `uv` and Node.

```bash
uv sync --locked
npm ci
uv run pywrangler dev
```

In another terminal:

```bash
curl http://localhost:8787/hello
```

The timed stream needs no setting:

```bash
curl -N http://localhost:8787/stream/timed
```

The Claude stream runs against the [stub API](../stub-claude-api/README.md) on the laptop. Start the stub in a second terminal, and read the port that it prints:

```bash
python3 ../stub-claude-api/stub_api.py --port 0
```

Then start the Worker with the address of the stub and a stub key. The stub key is plain text and not a secret. Both values live in the command only: `--var` gives each one to the local Worker as an environment binding. The local tool prints its own command when it starts, with both values.

```bash
uv run pywrangler dev --var ANTHROPIC_BASE_URL:http://127.0.0.1:<port> --var ANTHROPIC_API_KEY:stub-key-that-is-not-a-secret
curl -N http://localhost:8787/stream/claude
```

Never start the Worker on the laptop with a real key, and never make a `.dev.vars` file for it.

The clock of the local runtime advances while code runs. The clock of a deployed Worker advances only after input or output. So a local run does not prove `unit_ms` for the deployed Worker.

## Run the checks

```bash
uv run pytest
```

The checks start the Worker with `pywrangler dev` as a real process and call it over HTTP. Three checks break a bundled library, so the Worker must name the failed import. A broken library must never reach a deploy. So the checks do not run the tool in this folder: `workcopy.py` copies the folder to a temporary place outside the repository and installs the tools there, each from its lock file. The copy leaves out the tool folders and every secret file that the `.gitignore` of the repository names.

The checks of the stream routes start the stub API as a second process. They give the address of the stub and the stub key to the Worker with `--var`, on the command of the local tool. They first take every `ANTHROPIC_` variable of the shell out of the test process, so no real key reaches the tool or the stub. No check calls the real API. All checks together take about two minutes.

## Deploy

The deploy needs the sign-in of the owner to Cloudflare (`wrangler login`). The token of the sign-in sits in wrangler's own config, outside the repository. Nobody reads, prints or copies it.

```bash
uv run pywrangler deploy
```

The public address is `https://hello-python-worker.chromist-warehouse.workers.dev`. The Worker has no preview address.

The owner places `ANTHROPIC_API_KEY` as a Worker secret, in a later step of the slice. `ANTHROPIC_BASE_URL` is never set on the deployed Worker.

## The files

| File | What it holds |
|---|---|
| `src/main.py` | The Worker: the routes, and the answers before a stream |
| `src/claude_stream.py` | The one request to the Claude API, and the reading of the key |
| `src/sdk_transport.py` | The HTTP transport that the SDK gets |
| `src/stream_events.py` | The form of an event, and the timed stream |
| `wrangler.jsonc` | The name of the Worker, its entry file, its compatibility date and the observability setting |
| `workcopy.py` | The step that makes a work copy for the checks |
| `tests/conftest.py` | The one work copy that the checks share |
| `tests/test_hello.py` | The checks at `GET /hello` |
| `tests/test_streams.py` | The checks at the two stream routes, against the stub API |
