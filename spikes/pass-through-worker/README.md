# The pass-through Worker of path 1

Spike code of slice M0-3. It is throwaway code. The spec is [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md).

The Worker stands in front of the [hello service of path 1](../hello-render/README.md), as the edge guard will stand in front of Telmi's service. It answers `GET /hello` with the status and the body of the Render service's `GET /hello`, unchanged. It adds one response header, `x-upstream-ms`. It reads no key, no secret and no binding.

It is a JavaScript Worker. The language is a choice of the spike and binds nothing for the edge guard.

## What it answers

| Request | Answer |
|---|---|
| `GET /hello`, with no query string | The status, the headers and the body of the upstream answer, and the header `x-upstream-ms` |
| Another path, another method, or `/hello` with a query string that is not empty | HTTP 404, and no upstream request |

- **`x-upstream-ms`.** The milliseconds from the start of the upstream request until the status and the headers of the upstream answer arrive. The body then streams through, so the header does not hold the time of the body.
- **One upstream request.** The Worker makes one upstream request for each `GET /hello`. It makes no retry and no wake request, and it sets no timeout. It does not follow a redirect: a redirect of the upstream comes back as it is.
- **An error of the upstream.** An error status comes back unchanged, with its body. When the upstream gives no answer at all, the Worker has none either, and the platform answers with its own error.

## The upstream address

The address is the variable `UPSTREAM_HELLO_URL` in `wrangler.jsonc`. It is a plain setting and not a secret. The Worker reads the address from that setting only: no path, no query string, no header and no body of a request can choose or change it.

The upstream request is a new request. It carries the `Accept` header of the request and no other part of it. Render can show a loading page to a browser while a service starts, so the `Accept` header of the caller must reach Render as it is. The measurement script sends `Accept: application/json`. When a request has no `Accept` header, the upstream request has none.

A header that names another address, such as `X-Forwarded-Host`, gets no HTTP 404. The Worker ignores it, and the request goes to the fixed address.

## Run it on the laptop

The commands run in this folder. They need Node 22 or later.

```bash
npm ci
npx wrangler dev --var UPSTREAM_HELLO_URL:http://127.0.0.1:8000/hello
```

`--var` puts a local address in the place of the fixed one. The hello service of path 1 must run on that port: see its README. In another terminal:

```bash
curl -i http://localhost:8787/hello
```

## Run the checks

The checks need Node 22 or later and `uv`.

```bash
npm test
npm run typecheck
```

The checks start three units on the loopback address: the hello service of path 1 as a real process, a recording server in front of it, and the Worker under `wrangler dev`. The recording server is the upstream address of the Worker. It keeps every request that it gets, so a check can prove that a refused request made no upstream request. A fourth server stands for another address, and no request may reach it.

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
| `wrangler.jsonc` | The name of the Worker, its compatibility date and the upstream address |
| `jsconfig.json` | The settings of the type check |
| `tests/harness.js` | The local units of the checks |
| `tests/pass-through.test.js` | The checks |
