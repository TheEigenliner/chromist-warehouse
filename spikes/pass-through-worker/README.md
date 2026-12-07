# The pass-through Worker of path 1

Spike code of slices M0-3 and M0-4. It is throwaway code. The specs are [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md) and [M0-4. Worker streams one answer](../../docs/specs/m0-4-worker-streams-one-answer.md).

The Worker stands in front of the [hello service of path 1](../hello-render/README.md), as the edge guard will stand in front of Telmi's service. It forwards three requests to the same path of the Render service: `GET /hello`, `GET /stream/timed` and `GET /stream/claude`. It answers each with the status, the headers and the body of the Render service's answer, unchanged. It adds one response header, `x-upstream-ms`.

It reads no key, no secret and no binding, and it never calls the Claude API. The hello service makes that call. The Worker's one upstream request goes to the Render service.

It is a JavaScript Worker. The language is a choice of the spike and binds nothing for the edge guard.

## What it answers

| Request | Answer |
|---|---|
| `GET /hello`, `GET /stream/timed` or `GET /stream/claude`, with no query string | The status, the headers and the body of the upstream answer to the same request, and the header `x-upstream-ms` |
| Another path, another method, or a route with a query string that is not empty | HTTP 404, and no upstream request |

- **`x-upstream-ms`.** The milliseconds from the start of the upstream request until the status and the headers of the upstream answer arrive. The body then streams through, so the header does not hold the time of the body. For a stream it is the wait for the first byte of the answer.
- **The body is a stream.** The Worker hands the body of the upstream answer on as it arrives. It reads no event of a stream and changes none. It sets no header against buffering or compression, so the measurement run shows what the platform does.
- **One upstream request.** The Worker makes one upstream request for each request to a route. It makes no retry and no wake request, and it sets no timeout. It does not follow a redirect: a redirect of the upstream comes back as it is.
- **An error of the upstream.** An error status comes back unchanged, with its body. The answer `no-key` of the Claude stream comes back this way. When the upstream gives no answer at all, the Worker has none either, and the platform answers with its own error.

## The upstream

The upstream is the variable `UPSTREAM_ORIGIN` in `wrangler.jsonc`: the scheme and the host of the Render service, with no path. It is a plain setting and not a secret. The Worker reads the upstream from that setting only: no path, no query string, no header and no body of a request can choose or change it.

The Worker adds the path of the route to the upstream. The path is always one of three fixed texts: `/hello`, `/stream/timed` or `/stream/claude`. A path in the setting has no effect.

The upstream request is a new request. It carries the `Accept` header of the request and no other part of it. Render can show a loading page to a browser while a service starts, so the `Accept` header of the caller must reach Render as it is. The measurement script sends `Accept: application/json` to `/hello`. When a request has no `Accept` header, the upstream request has none.

A header that names another address, such as `X-Forwarded-Host`, gets no HTTP 404. The Worker ignores it, and the request goes to the fixed upstream. A header or a body that names another prompt, model or token cap never reaches the Render service.

## Workers Logs

`wrangler.jsonc` turns the observability setting on, with invocation logs for every invocation. The CPU reading of M0-4 needs them: an invocation log holds the CPU time of the invocation. The setting takes effect with the next deploy. The Worker writes no log line of its own.

## Run it on the laptop

The commands run in this folder. They need Node 22 or later.

```bash
npm ci
npx wrangler dev --var UPSTREAM_ORIGIN:http://127.0.0.1:8000
```

`--var` puts a local upstream in the place of the fixed one. The hello service of path 1 must run on that port: see its README. Its README also gives the local run against the stub API, which the Claude stream needs. In another terminal:

```bash
curl -i http://localhost:8787/hello
```

```bash
curl -N http://localhost:8787/stream/timed
```

`-N` turns off the buffer of `curl`, so each event shows when it arrives.

## Run the checks

The checks need Node 22 or later and `uv`.

```bash
npm test
npm run typecheck
```

The checks start three units on the loopback address: the hello service of path 1 as a real process, a recording server in front of it, and the Worker under `wrangler dev`. The recording server is the upstream of the Worker. It keeps every request that it gets, so a check can prove that a refused request made no upstream request. It hands each body on chunk by chunk. A fourth server stands for another address, and no request may reach it.

The checks of the stream routes also start the [stub API](../stub-claude-api/README.md) as a real process, behind the hello service. The hello service gets the address of the stub and a stub key that is not a secret, in the environment of its process only. The checks read when each event arrives at the test client. They fail when the events of a stream arrive together. No check calls the real API, and no check needs a key.

The checks take every `ANTHROPIC_` variable of the shell out of the environment of each unit. The two test files run one after the other, because each starts its own Worker in this folder.

## Deploy

The deploy needs the sign-in of the owner to Cloudflare (`wrangler login`). The token of the sign-in sits in wrangler's own config, outside the repository. Nobody reads, prints or copies it.

```bash
npx wrangler deploy
```

The public address is `https://pass-through-worker.chromist-warehouse.workers.dev`. The Worker has no preview address.

## The tools and their lock file

| Tool | What it is for |
|---|---|
| `wrangler` | The local run and the deploy |
| `typescript` and `@cloudflare/workers-types` | The type check of `src/index.js` |

All three are development dependencies in `package.json`, and `package-lock.json` is their lock file. The checks use the test runner of Node and need no other package. wrangler writes `.wrangler/`, which the `.gitignore` of the repository lists.

## The files

| File | What it holds |
|---|---|
| `src/index.js` | The Worker |
| `wrangler.jsonc` | The name of the Worker, its compatibility date, the observability setting and the upstream |
| `jsconfig.json` | The settings of the type check |
| `tests/harness.js` | The local units of the checks, and the reader of a stream |
| `tests/pass-through.test.js` | The checks of M0-3, on `GET /hello` |
| `tests/streams.test.js` | The checks of M0-4, on the two stream routes |
