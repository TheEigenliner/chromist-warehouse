# The hello service of path 1 (Render)

Spike code of slice M0-3. It is throwaway code. The spec is [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md).

The service answers `GET /hello` with the hello contract of the spec. It loads FastAPI, the Anthropic SDK and psycopg 3 when it starts, and it calls neither the Anthropic SDK nor psycopg. It reads no key and no secret, and it makes no request to another host.

## Run it on the laptop

The commands run in this folder. They need `uv`.

```bash
uv sync --locked
PORT=8000 HELLO_BIND_HOST=127.0.0.1 uv run python main.py
curl http://127.0.0.1:8000/hello
```

`rss_bytes` is `null` on macOS, because macOS has no `/proc/self/statm`. On Linux it is the current resident memory of the process.

## Run the checks

```bash
uv run pytest
```

The checks start the service as a real process and call `GET /hello` over HTTP. The checks of the memory reader take the path of the `statm` file and the page size, so they do not depend on the operating system.

## The values for the Render form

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
