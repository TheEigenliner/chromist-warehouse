# MCP transport and hosting facts

All sources read on 2026-11-20. Only primary sources were used: the MCP specification and its GitHub organisation, the official Python SDK, Cloudflare's documentation, and Anthropic's client documentation.

## Summary

- **The current spec is `2026-07-28`.** It is stateless: there is no `initialize` handshake and no `Mcp-Session-Id`. Every request carries its protocol version in `_meta` and in the `MCP-Protocol-Version` header. The remote transport is **Streamable HTTP**: one endpoint, each message is a POST, and the reply is plain JSON or a per-request SSE stream. The old HTTP+SSE transport is Deprecated.
- **No authentication is allowed.** The spec says "Authorization is **OPTIONAL**". Streamable HTTP says servers **SHOULD** authenticate, which is not a MUST. Claude lists `none` (authless) as "Supported by default".
- **The spec makes two security rules mandatory.** Servers MUST validate the `Origin` header, and the tools page says servers MUST "Rate limit tool invocations".
- **Python SDK:** `mcp` v2.3.0 (2026-10-02) is stable. It serves 2026-07-28 and every earlier revision from one `MCPServer`, and a tool is a `@mcp.tool()` function. The return type annotation becomes `outputSchema`, and the result carries both `content` and `structuredContent`.
- **Hosting:** a Python server on a free host behind a Worker looks feasible on paper. The Free plan's 10 ms CPU limit does not count time spent waiting on `fetch()`, and HTTP Workers have no duration limit while the client stays connected. Cloudflare's own MCP tooling (`createMcpHandler`) is JavaScript/TypeScript only. No Python MCP-on-Workers path is documented.
- **Clients:** claude.ai, Claude Desktop and the mobile apps use custom connectors. The Free plan allows **one** custom connector, and the server must be public HTTPS on port 443. Claude Code needs a Pro, Max, Ultra, Team, Enterprise or Console account. MCP Inspector is also an option.
- **The biggest contradiction with plan.md is "per-caller rate limits at the edge".** An unauthenticated 2026-07-28 request carries no caller identity. Every claude.ai connector request comes from one Anthropic range, `160.79.104.0/21`, so per-IP limits would put all claude.ai users in one bucket.

---

## 1. Specification

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Current version | `2026-07-28` ("The **current** protocol version is 2026-07-28") | https://modelcontextprotocol.io/specification/versioning | 2026-11-20 |
| Model | Stateless. The `initialize` handshake is removed, and every request carries `io.modelcontextprotocol/protocolVersion`, `clientCapabilities` and `clientInfo` in `_meta`. Servers MUST implement `server/discover`. | https://modelcontextprotocol.io/specification/2026-07-28/changelog | 2026-11-20 |
| Standard transports | stdio, and Streamable HTTP ("each message is an HTTP POST to a single MCP endpoint; replies arrive as a JSON object or a request-scoped SSE stream") | https://modelcontextprotocol.io/specification/2026-07-28/basic/transports | 2026-11-20 |
| Removed from Streamable HTTP in 2026-07-28 | The GET stream endpoint, protocol-level sessions (`Mcp-Session-Id`, DELETE), and resumability (`Last-Event-ID`). Long-lived notifications now use a `subscriptions/listen` POST. | https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http | 2026-11-20 |
| Server response choice | For a request, the server "MUST return either `Content-Type: application/json` ... or `Content-Type: text/event-stream`". The client MUST support both. | same | 2026-11-20 |
| Required request headers | `MCP-Protocol-Version`, `Mcp-Method` (all requests), and `Mcp-Name` (`tools/call`, `resources/read`, `prompts/get`). A header that does not match the body gets `400` with `HeaderMismatch` (-32020). | same | 2026-11-20 |
| Server security on Streamable HTTP | "Servers MUST validate the `Origin` header". An invalid Origin gets 403. Bind to localhost when local. "Servers SHOULD implement proper authentication". | same | 2026-11-20 |
| SSE buffering | Servers SHOULD send `X-Accel-Buffering: no` on SSE responses. A keep-alive comment is encouraged on long-lived streams. | same | 2026-11-20 |
| Deprecated | HTTP+SSE transport (since 2025-03-26), Roots, Sampling, Logging, Dynamic Client Registration, and `includeContext` values. None are removed yet. | https://modelcontextprotocol.io/specification/2026-07-28/deprecated | 2026-11-20 |
| Legacy clients | "Legacy" means 2025-11-25 and earlier, which use the `initialize` handshake. A legacy client talking to a modern-only server **fails**. A dual-era server MAY serve both eras on the same endpoint. | https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning | 2026-11-20 |
| Authorization | "Authorization is **OPTIONAL** for MCP implementations." When it is used, it is OAuth 2.1 with Protected Resource Metadata (RFC 9728). Client ID Metadata Documents are the SHOULD, and DCR is a deprecated MAY. | https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization | 2026-11-20 |
| Unauthenticated public server permitted? | **Yes.** Authorization is OPTIONAL and transport authentication is only a SHOULD. The other MUSTs still apply: Origin validation, input validation, access controls and rate limiting (see below). | authorization page and Streamable HTTP page above | 2026-11-20 |
| Tool security MUSTs | "Servers MUST: Validate all tool inputs; Implement proper access controls; Rate limit tool invocations; Sanitize tool outputs" | https://modelcontextprotocol.io/specification/2026-07-28/server/tools | 2026-11-20 |

## 2. Official Python SDK

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Package and latest release | `mcp`, v2.3.0, published 2026-10-02. v1.x is in maintenance mode (security fixes only), and its latest release is v1.30.0 (2026-09-07). | https://github.com/modelcontextprotocol/python-sdk/releases/tag/v2.3.0 | 2026-11-20 |
| Protocol support | v2.0.0 (2026-07-28) "supports the 2026-07-28 revision ... and serves every earlier revision from the same server" with "nothing to configure" | https://github.com/modelcontextprotocol/python-sdk/releases/tag/v2.0.0 | 2026-11-20 |
| Python version | 3.11+ | https://github.com/modelcontextprotocol/python-sdk | 2026-11-20 |
| Server class | `FastMCP` was renamed `MCPServer`. A tool is declared with `@mcp.tool()`, and its type hints and docstring become the schema. | same, and the v2.0.0 notes | 2026-11-20 |
| Structured output | The return annotation becomes `outputSchema`. Objects (Pydantic models, TypedDict, dataclasses, `dict[str, ...]`) are not wrapped. Scalars and `list[...]` are wrapped as `{"result": ...}`. The tool still emits `content` text. `structured_output=False` opts out. | https://py.sdk.modelcontextprotocol.io/servers/structured-output/ | 2026-11-20 |
| HTTP deployment | Use `mcp.streamable_http_app(...)` as an ASGI app under uvicorn. On 2026-07-28 any worker can serve any request. Legacy clients get in-memory sessions (sticky routing needed) unless `stateless_http=True`. | https://py.sdk.modelcontextprotocol.io/run/deploy/ | 2026-11-20 |
| Host and Origin allowlist | By default only localhost hosts are accepted. Anything else gets `421` or `403`, so `TransportSecuritySettings(allowed_hosts=[...])` must be set before deploying. | same | 2026-11-20 |
| Body limit | Streamable HTTP servers reject bodies over 4 MiB with 413 | v2.0.0 release notes | 2026-11-20 |

Minimal tool, copied from the SDK README (https://github.com/modelcontextprotocol/python-sdk):

```python
from mcp.server import MCPServer

mcp = MCPServer("Demo")

@mcp.tool()
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b
```

## 3. Hosting

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Workers Free: requests | 100,000 a day per account, reset at 00:00 UTC. Error 1027 when exceeded. | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Workers Free: CPU | 10 ms per HTTP request. "Waiting on network requests (such as `fetch()` ...) does **not** count toward CPU time." | same | 2026-11-20 |
| Workers: duration | "There is no hard limit on duration for HTTP-triggered Workers. As long as the client remains connected, the Worker can continue processing ... and streaming a response body." `waitUntil()` allows up to 30 s more. Runtime updates give 20 min of grace. | same | 2026-11-20 |
| Workers Free: other | 50 subrequests per request, 6 simultaneous outgoing connections, 128 MB memory, 1 s startup | same | 2026-11-20 |
| Cloudflare MCP server API | `createMcpHandler` from the Agents SDK: stateless, Streamable HTTP only, no Durable Object needed, targets `@modelcontextprotocol/server@2.3.1`. It accepts legacy clients by default (`legacy: "stateless"`). `McpAgent` is deprecated. | https://developers.cloudflare.com/agents/model-context-protocol/apis/handler-api/ | 2026-11-20 |
| Authless template | `npm create cloudflare@latest -- remote-mcp-server-authless --template=cloudflare/ai/demos/remote-mcp-authless` (page updated 2026-10-27) | https://developers.cloudflare.com/agents/guides/remote-mcp-server/ | 2026-11-20 |
| Languages for Cloudflare MCP | JavaScript and TypeScript only in every MCP page. Python Workers exist (Pyodide, FastAPI supported, `python_workers` flag), but no Cloudflare page shows a Python MCP server. | https://developers.cloudflare.com/agents/model-context-protocol/protocol/transport/ ; https://developers.cloudflare.com/workers/languages/python/ | 2026-11-20 |
| Python Workers beta or GA | **Not confirmed** on this page, which does not state it. The [hosting research](./hosting-free-tiers.md) found the GA announcement of 2026-09-21. | https://developers.cloudflare.com/workers/languages/python/ | 2026-11-20 |
| Python MCP SDK running inside a Python Worker | **Not confirmed.** No primary source covers it. | none | 2026-11-20 |
| Long-lived connection needs | 2026-07-28 needs no long-lived connection for tools: each call is one POST, and a JSON reply is allowed. Only `subscriptions/listen` is long-lived, and a read-only catalogue does not need it (the SDK has `MCPServer(subscriptions=False)`). | Streamable HTTP page; https://github.com/modelcontextprotocol/python-sdk/releases/tag/v2.3.0 | 2026-11-20 |
| Python behind a Worker: feasible? | **Feasible on paper, not yet tested.** The Worker would pass each POST through to the Python host. Time spent waiting on the backend uses no CPU time, and streaming passes through. Cold-start wake time against client connect timeouts is **not confirmed**. claude.ai documents a 240 s tool call timeout but no connect timeout. Free-host facts (Render) are outside this note and remain an M0 spike item. | facts above; https://claude.com/docs/connectors/building/index.md | 2026-11-20 |

## 4. Clients

| Client | Can connect to a public remote server? | Plan or setting | Source URL | Date read |
|---|---|---|---|---|
| claude.ai web, Claude Desktop, mobile apps, Cowork | Yes, as a **custom connector**: Customize > Connectors > Add custom connector, with Authentication set to "No sign-in". | Free, Pro, Max, Ultra, Team and Enterprise. "Free users are limited to one custom connector." On Team and Enterprise only an Owner adds it. | https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp ; https://claude.com/docs/connectors/custom/remote-mcp | 2026-11-20 |
| (same) network rules | Connections come from Anthropic's cloud (`160.79.104.0/21`) and need public DNS with an IPv4 A record, port 443 only, and no redirect to another host. A WAF or rate limiter that blocks this range breaks the connection. | as above | https://claude.com/docs/connectors/building/authentication.md ; https://claude.com/docs/connectors/building/troubleshooting.md | 2026-11-20 |
| (same) transports and limits | Streamable HTTP, plus legacy HTTP+SSE. Tool results up to about 150,000 characters, tool call timeout 240 s. Text and image results; no sampling or resource subscriptions. | | https://claude.com/docs/connectors/building/index.md | 2026-11-20 |
| (same) protocol version | **Not confirmed.** The docs name the 2025-03-26, 2025-06-18 and 2025-11-25 *authorization* specs only. Whether claude.ai's core client speaks 2026-07-28 is not stated, so a server must assume legacy clients. | | same | 2026-11-20 |
| Claude Code | Yes: `claude mcp add --transport http <name> <url>`. It also picks up claude.ai connectors. On the v2 runtime it negotiates 2026-07-28 and falls back to older revisions. | Requires "a Pro, Max, Ultra, Team, Enterprise, or Console account. The free claude.ai plan does not include Claude Code access." Output limit 25,000 tokens by default (`MAX_MCP_OUTPUT_TOKENS`). | https://code.claude.com/docs/en/mcp ; https://code.claude.com/docs/en/setup | 2026-11-20 |
| MCP Inspector | Official test client (v2.16.0, 2026-11-18). Free, needs no account. | none | https://github.com/modelcontextprotocol/inspector/releases | 2026-11-20 |

## 5. Abuse control at the edge

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Spec requirement | Servers MUST rate limit tool invocations | https://modelcontextprotocol.io/specification/2026-07-28/server/tools | 2026-11-20 |
| No caller identity without auth | 2026-07-28 has no session. `clientInfo` is self-reported by the client. Every claude.ai connector request comes from `160.79.104.0/21`. | changelog; https://claude.com/docs/connectors/building/authentication.md | 2026-11-20 |
| Workers Rate Limiting binding | `limit({key})` with a period of 10 or 60 s. Limits are "approximate and apply separately in each Cloudflare location". IP keys are "not recommended". For strict limits Cloudflare points to Durable Objects. Free-plan availability is **not confirmed** (not stated). | https://developers.cloudflare.com/workers/runtime-apis/bindings/rate-limit/ | 2026-11-20 |
| Durable Objects on Free | Available (SQLite-backed only): 100,000 requests a day and 13,000 GB-s a day | https://developers.cloudflare.com/workers/platform/pricing/ | 2026-11-20 |
| WAF rate limiting rules | Free zone plan: 1 rule, counted by IP, 10 s period. It works on a zone (domain). Whether it applies to a `workers.dev` subdomain is **not confirmed**. | https://developers.cloudflare.com/waf/rate-limiting-rules/ | 2026-11-20 |
| Caching | `tools/list` results must carry `ttlMs` and `cacheScope` (`"public"` allows shared caching), which cuts repeat list calls | https://modelcontextprotocol.io/specification/2026-07-28/changelog | 2026-11-20 |

A pattern these sources support:
1. Keep an exact global daily counter for MCP calls in one Durable Object. Use a second counter for embedding calls, which switches search to keyword mode when it runs out.
2. Add a coarse, approximate per-IP limit with the Rate Limiting binding, with a separate and larger bucket for `160.79.104.0/21`.
3. Return a `429` or an `isError: true` result when a limit is hit.
4. Remember that MCP calls share the account's 100,000 Workers requests a day with the shop front. A legacy client spends extra requests on `initialize` and `tools/list`.

---

## Tool definition shape (2026-07-28)

A tool has:
- `name` (required).
- Optional `title`, `description` and `icons`.
- `inputSchema` (required). It is a JSON Schema object whose root must be `"type": "object"`, and it defaults to 2020-12.
- Optional `outputSchema`: any JSON Schema, which describes `structuredContent`.
- Optional `annotations`: `title`, `readOnlyHint` (default false), `destructiveHint` (default true), `idempotentHint` and `openWorldHint` (default true). Clients must treat annotations as untrusted.

`tools/list` results must include `resultType`, `ttlMs` and `cacheScope`. Sources: https://modelcontextprotocol.io/specification/2026-07-28/server/tools and https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2026-07-28/schema.ts

```json
{
  "name": "get_weather_data",
  "title": "Weather Data Retriever",
  "description": "Get current weather data for a location",
  "inputSchema": {
    "type": "object",
    "properties": { "location": { "type": "string", "description": "City name or zip code" } },
    "required": ["location"]
  },
  "outputSchema": {
    "type": "object",
    "properties": {
      "temperature": { "type": "number" },
      "conditions": { "type": "string" },
      "humidity": { "type": "number" }
    },
    "required": ["temperature", "conditions", "humidity"]
  },
  "annotations": { "readOnlyHint": true, "openWorldHint": false }
}
```

(Adapted from the spec's output-schema example. The `annotations` line is added, using fields from `ToolAnnotations` in schema.ts.)

## Tool result shape (2026-07-28)

A `tools/call` result (`CallToolResult`) has these fields:
- `resultType`: required. It is `"complete"` for a normal result. A client MUST treat a missing value from an older server as `"complete"`.
- `content`: required. It is an array of content blocks: `text`, `image`, `audio`, `resource_link` or `resource`.
- `structuredContent`: optional. It can be any JSON value, and it MUST conform to `outputSchema` when the tool declares one. For backwards compatibility, a tool that returns `structuredContent` SHOULD also return the serialised JSON in a text block.
- `isError`: optional, default false.

Errors are reported in two ways:
- A tool execution error, such as bad input or no results, is a normal result with `isError: true`, so the model can self-correct.
- An unknown tool or a malformed request is a JSON-RPC `error` (for example `-32602`).

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "result": {
    "resultType": "complete",
    "content": [
      { "type": "text", "text": "{\"temperature\": 22.5, \"conditions\": \"Partly cloudy\", \"humidity\": 65}" }
    ],
    "structuredContent": { "temperature": 22.5, "conditions": "Partly cloudy", "humidity": 65 }
  }
}
```

(Copied from https://modelcontextprotocol.io/specification/2026-07-28/server/tools)

---

## Contradictions with plan.md

This section compares the note with plan.md as it stood on 2026-11-20. The plan has changed since.

1. **Open decision 7, "per-caller rate limits at the edge".** An unauthenticated MCP request has no caller identity. There is no session, and `clientInfo` is self-reported. Every claude.ai, Desktop and mobile user arrives from Anthropic's `160.79.104.0/21`, so a per-IP limit treats them all as one caller. Cloudflare also advises against IP keys and says its binding is approximate per location. The honest wording is: a global daily cap, plus a coarse per-IP limit with a separate bucket for Anthropic's range. True per-caller limits need authentication. (Sources: §4, §5.)
2. **Open decision 7, "per-caller rate limits" as the only protection.** The spec makes rate limiting a MUST, and claude.ai fails to connect if a rate limiter or WAF blocks its range. A limit set too tight breaks the main demo client. (Sources: tools page; troubleshooting page.)
3. **Section 10: "Python support on Workers [is] to verify."** Python Workers exist, but Cloudflare's MCP server tooling (`createMcpHandler`, the authless template) is JavaScript/TypeScript only. If the MCP server lives in the Python backend, the Worker can only proxy it. A TypeScript Worker that is itself the MCP server would break the plan's "Python backend" framing. (Sources: §3.)
4. **M10 "concepts" lists local versus remote transports and authentication, "current spec to verify".** These are now verified, and the current spec has no sessions, so the SDK's legacy session behaviour applies only to older clients. M10 should build on 2026-07-28 statelessness and dual-era support. Building on the old SSE or session model would be wrong. Whether claude.ai speaks 2026-07-28 is not confirmed, so the server must stay dual-era (Python SDK v2 does this by default). (Sources: §1, §4.)
5. **Section 5, "Edge guard ... checks Turnstile".** Turnstile cannot protect an MCP endpoint, because MCP clients are not browsers. M10 already notes this ("A public endpoint as a path around Turnstile and quotas"), but section 5 implies everything sits behind Turnstile. (Source: inference from the client docs in §4: claude.ai connects server-side from Anthropic's cloud.)
6. **"The real consumer used in the demo" (M10 decision), and the zero-spend rule.** Claude Code needs a paid plan or a Console account. On the Free plan, claude.ai allows only one custom connector. The owner's plan includes API credit, so a paid plan is assumed, but the demo client choice should say which plan it relies on. MCP Inspector is the free fallback. (Sources: §4.)
7. **Section 7 quota maths.** The Workers Free limit of 100,000 requests a day is shared by every Worker on the account. A scenario of 50,000 overnight searches would use half the shop front's daily request budget before any customer arrives. (Source: Workers limits.)

## Not confirmed

- Whether claude.ai, Desktop and mobile connectors speak protocol 2026-07-28. The docs are silent and cite only the ≤2025-11-25 auth specs.
- Whether the `mcp` Python SDK runs inside a Python Worker. Python Workers are GA, as the [hosting research](./hosting-free-tiers.md) found.
- Whether the Workers Rate Limiting binding is on the Free plan.
- Whether WAF rate-limiting rules apply to `workers.dev`.
- The claude.ai connect or handshake timeout, against a free host's cold start (only the 240 s tool call timeout and the 10 s OAuth endpoint timeout are documented).
- Free Python host facts (Render sleep, wake time, RAM, card at sign-up). These are outside this note and remain M0 spike checks.
