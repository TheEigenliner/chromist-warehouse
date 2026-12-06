# The hello service of path 2 (a Python Worker)

Spike code of slice M0-3. It is throwaway code. The spec is [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md).

The Worker answers `GET /hello` with the hello contract of the spec, and `path` is `python-worker`. It loads FastAPI and the Anthropic SDK, and it never calls the Anthropic SDK. It imports no Postgres driver. It reads no key, no secret and no binding, and it makes no request to another host.

## What differs from path 1

- **The start of an instance.** Cloudflare runs the top level of `src/main.py` once, at deploy time, and keeps a snapshot of the memory ([how Python Workers work](https://developers.cloudflare.com/workers/languages/python/how-python-workers-work/), read on 2026-12-06). The runtime gives no randomness at the top level: `uuid.uuid4()` there stops the Worker with an `OSError`. The clock at the top level reads zero. So the Worker makes `instance_id` and the start time at the first request of an isolate. `uptime_s` is the time since that first request.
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

## Run the checks

```bash
uv run pytest
```

The checks start the Worker with `pywrangler dev` as a real process and call `GET /hello` over HTTP. Three checks break a bundled library, so the Worker must name the failed import. A broken library must never reach a deploy. So the checks do not run the tool in this folder: `workcopy.py` copies the folder to a temporary place outside the repository and installs the tools there, each from its lock file. The copy leaves out the tool folders and every secret file that the `.gitignore` of the repository names. The checks take about one minute.

## Deploy

The deploy needs the sign-in of the owner to Cloudflare (`wrangler login`). The token of the sign-in sits in wrangler's own config, outside the repository. Nobody reads, prints or copies it.

```bash
uv run pywrangler deploy
```

The public address is `https://hello-python-worker.chromist-warehouse.workers.dev`. The Worker has no preview address.

## The files

| File | What it holds |
|---|---|
| `src/main.py` | The Worker |
| `wrangler.jsonc` | The name of the Worker, its entry file and its compatibility date |
| `workcopy.py` | The step that makes a work copy for the checks |
| `tests/test_hello.py` | The checks at `GET /hello` |
