# Hosting free tiers and card requirements

All sources read 2026-11-20. Primary sources only (provider docs, pricing, limits and terms pages; Cloudflare's own blog counts as the provider). Anything resting only on a forum or third-party page is marked "not confirmed".

## Summary

- **Yes, on paper the section 10 stack passes the zero-spend, no-card rule.** Cloudflare (Workers, static assets, KV/D1/Durable Objects, Turnstile, Workers AI), Render's free web service, Neon Free and GitHub Actions on a public repo are all documented as free with no card needed for the free tier.
- **One residual risk:** Render's terms allow card verification holds, and forum users report being asked for a card on some free signups. Render's own docs never require one. Measure it in the M0 signup.
- **Cloudflare now says to start new projects on Workers (static assets), not Pages.** Pages still works, but new features go to Workers. Static asset requests are free and unlimited on both.
- **Do not count quota in KV.** KV Free allows 1,000 writes a day and 1 write a second per key, and it is eventually consistent. Use a Durable Object (single-threaded, strongly consistent, on the Free plan with SQLite storage) or D1.
- **The Worker can wait on a waking backend.** HTTP Workers have no hard duration limit while the client stays connected, and time spent waiting on `fetch` is not CPU time. Streaming pass-through is documented. SSE is not named, so it still needs an M0 test.
- **Python Workers went GA on 2026-09-21.** Whether a streamed Claude call fits in 10 ms of CPU is not documented. It stays an M0 measurement.
- **Fallback hosts with no card:** Railway Free ($1 a month of usage, 0.5 GB RAM) and Vercel Hobby (Python functions with streaming) are documented. Hugging Face (Docker/Gradio Spaces now need a paid plan), Koyeb (card), Fly.io (card after trial) and Google Cloud Run (billing account) fail. PythonAnywhere Free has no card requirement but cannot reach Neon.

## 1. Cloudflare Workers free plan

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Requests per day | 100,000 a day. Resets at midnight UTC. Over the limit: Error 1027 (fail-closed routes) or the Worker is bypassed (fail-open routes) | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| CPU time per invocation | 10 ms. Over it: Error 1102 "Worker exceeded resource limits" | https://developers.cloudflare.com/workers/platform/limits/ ; https://developers.cloudflare.com/workers/platform/pricing/ | 2026-11-20 |
| What counts as CPU | "Waiting on network requests (such as `fetch()` calls, KV reads, or database queries) does not count toward CPU time" | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Subrequests | 50 per invocation. Each redirect counts | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Simultaneous open connections | 6 waiting for response headers. A 7th is queued | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Wall-clock / waiting on upstream `fetch` | "There is no hard limit on duration for HTTP-triggered Workers." Subrequests have no set time limit. The Worker keeps running while the client stays connected. After the client disconnects, `ctx.waitUntil()` gives up to 30 s | https://developers.cloudflare.com/workers/platform/limits/ ; https://developers.cloudflare.com/workers/best-practices/workers-best-practices/ | 2026-11-20 |
| Memory per isolate | 128 MB (JS heap plus WebAssembly) | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Startup | Global scope must parse and run within 1 second | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Worker size / count | 64 MiB uncompressed. 100 Workers per account | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Streaming pass-through | "Workers do not need to prepare an entire response body before returning a `Response`." Use Streams "to avoid buffering large requests or responses in memory." Pattern: `new Response(response.body, response)` | https://developers.cloudflare.com/workers/runtime-apis/streams/ | 2026-11-20 |
| Long streams | "A Worker that is still streaming a response body remains active without `ctx.waitUntil()`" | https://developers.cloudflare.com/workers/best-practices/workers-best-practices/ | 2026-11-20 |
| SSE (`text/event-stream`) through a Worker without buffering | **Not confirmed.** Neither the Streams page nor the best-practices page names SSE. Generic body streaming is documented. SSE through a proxying Worker needs the M0 end-to-end test | https://developers.cloudflare.com/workers/runtime-apis/streams/ | 2026-11-20 |

## 2. Cloudflare Pages free plan, and Pages against Workers static assets

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Builds | 500 a month, 1 concurrent build, 20-minute timeout | https://developers.cloudflare.com/pages/platform/limits/ | 2026-11-20 |
| Files and size | 20,000 files per site (Free), 25 MiB per asset, 100 projects per account, 100 custom domains per project | https://developers.cloudflare.com/pages/platform/limits/ | 2026-11-20 |
| Bandwidth / static requests | "On both free and paid plans, requests to static assets are free and unlimited." No bandwidth figure is published | https://developers.cloudflare.com/pages/functions/pricing/ | 2026-11-20 |
| Pages Functions | Count towards the Workers Free daily request quota | https://developers.cloudflare.com/pages/functions/pricing/ | 2026-11-20 |
| Can a free site be paused | **Not confirmed either way.** No Cloudflare page describes pausing a free Pages or static-assets site. Static asset requests are free and unlimited. Only Worker-invoking requests hit the 100,000/day limit | https://developers.cloudflare.com/pages/functions/pricing/ ; https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/ | 2026-11-20 |
| Cloudflare's recommendation | Pages docs: "Workers is Cloudflare's primary platform for building applications. Start new projects with Workers." Best practices: "If you are starting a new project, use Workers instead of Pages." "Pages continues to work, but new features and optimizations are focused on Workers." | https://developers.cloudflare.com/pages/ ; https://developers.cloudflare.com/workers/best-practices/workers-best-practices/ | 2026-11-20 |
| Workers static assets pricing | "Requests to static assets are free and unlimited" | https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/ | 2026-11-20 |
| Worker in front of every asset (`run_worker_first`) | Matching requests invoke the Worker and are billed as Worker requests. On Free, over the limit they "will receive a 429 (Too Many Requests) response" instead of falling back to assets | https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/ | 2026-11-20 |
| Migration status | Migration from Pages is optional. Pages is not marked deprecated | https://developers.cloudflare.com/workers/static-assets/migration-guides/migrate-from-pages/ | 2026-11-20 |

Consequence: put the edge guard and the pages in one Worker with static assets. Leave assets outside `run_worker_first` so the pages keep serving even if the Worker's daily quota runs out.

## 3. Worker storage on the free plan, and an atomic quota counter

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| KV Free | 100,000 reads/day, 1,000 writes/day (different keys), 1 write/second to the same key, 1,000 deletes and 1,000 lists/day, 1 GB storage, 25 MiB value | https://developers.cloudflare.com/kv/platform/limits/ ; https://developers.cloudflare.com/workers/platform/pricing/ | 2026-11-20 |
| KV consistency | Eventually consistent. "Changes may take up to 60 seconds or more to be visible in other global network locations." "KV is not ideal for applications where you need support for atomic operations." It points to Durable Objects | https://developers.cloudflare.com/kv/concepts/how-kv-works/ | 2026-11-20 |
| Durable Objects Free | Available on Free, SQLite backend only. 100,000 requests/day, 13,000 GB-s/day, 5 M rows read/day, 100,000 rows written/day, 5 GB total storage | https://developers.cloudflare.com/workers/platform/pricing/ ; https://developers.cloudflare.com/durable-objects/platform/limits/ | 2026-11-20 |
| DO per-object storage on Free | **Not confirmed.** The limits page gives 10 GB per object in its table and "1 GB on the Free plan" in its FAQ. Irrelevant for a counter | https://developers.cloudflare.com/durable-objects/platform/limits/ | 2026-11-20 |
| DO semantics | "single-threaded and cooperatively multi-tasked". Storage is "transactional, and strongly consistent" | https://developers.cloudflare.com/durable-objects/concepts/what-are-durable-objects/ | 2026-11-20 |
| D1 Free | 10 databases, 500 MB per database, 5 GB per account, 50 queries per invocation. 5 M rows read/day, 100,000 rows written/day | https://developers.cloudflare.com/d1/platform/limits/ ; https://developers.cloudflare.com/workers/platform/pricing/ | 2026-11-20 |
| D1 semantics | "Each individual D1 database is inherently single-threaded, and processes queries one at a time" | https://developers.cloudflare.com/d1/platform/limits/ | 2026-11-20 |
| Which gives an atomic increment | **Durable Objects** (one object per counter serialises every increment, with strongly consistent storage) is the documented fit. **D1** also works, since an `UPDATE ... SET n = n + 1` runs on a single-threaded database (inference from the single-threaded statement; no D1 page names counters). **KV does not.** | as above | 2026-11-20 |

## 4. Cloudflare Turnstile

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Free plan | Up to 20 widgets, 10 hostnames per widget, "Unlimited challenges", 7-day analytics. No any-hostname widgets, no ephemeral IDs, no branding removal | https://developers.cloudflare.com/turnstile/plans/ | 2026-11-20 |
| Server-side check | `POST https://challenges.cloudflare.com/turnstile/v0/siteverify` with `secret` and `response`. Optional: `remoteip`, `idempotency_key`. Returns JSON with `success`, `challenge_ts`, `hostname`, `error-codes`, `action`, `cdata` | https://developers.cloudflare.com/turnstile/get-started/server-side-validation/ | 2026-11-20 |
| Token rules | Valid 300 seconds. Single use, though reuse detection is eventually consistent. Siteverify is mandatory: "Tokens can be forged." | https://developers.cloudflare.com/turnstile/get-started/server-side-validation/ | 2026-11-20 |
| Subrequest cost | A siteverify call from the Worker is one `fetch`, so one of the 50 subrequests (inference from the limits page) | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |

## 5. Python on Workers

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Status | Generally available: "Today, Python Workers are now generally available (GA)" (post dated 2026-09-21) | https://blog.cloudflare.com/python-workers-ga/ | 2026-11-20 |
| Free plan | Cloudflare: "for many use cases, Python Workers are completely free". Same 100,000 requests/day and 10 ms CPU | https://blog.cloudflare.com/python-workers-advancements/ | 2026-11-20 |
| Runtime | Pyodide (CPython on WebAssembly) in a V8 isolate. A memory snapshot is taken at deploy time to cut cold starts. Needs the `python_workers` compatibility flag | https://developers.cloudflare.com/workers/languages/python/how-python-workers-work/ ; https://developers.cloudflare.com/workers/languages/python/ | 2026-11-20 |
| Packages | Pure-Python and PyEmscripten packages from PyPI, plus packages bundled in Pyodide. "Some packages may not yet be available as PyEmscripten wheels" | https://developers.cloudflare.com/workers/languages/python/packages/ | 2026-11-20 |
| Stdlib gaps | `threading` and `multiprocessing` import but do not work | https://developers.cloudflare.com/workers/languages/python/stdlib/ | 2026-11-20 |
| HTTP clients | The GA post says HTTP clients now route through JS `fetch`, so `openai`, `langchain` and `mcp` run. **The `anthropic` SDK is not named: not confirmed** | https://blog.cloudflare.com/python-workers-ga/ | 2026-11-20 |
| Cold start | Mean 1.027 s with httpx, fastapi and pydantic loaded (Cloudflare's benchmark) | https://blog.cloudflare.com/python-workers-advancements/ | 2026-11-20 |
| Memory | 128 MB per isolate applies (Wasm included) | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |
| Streaming Claude under 10 ms CPU | **Not confirmed.** Waiting on `fetch` is free of CPU, but no page says whether snapshot restore, imports or per-chunk SSE parsing in Pyodide count against the 10 ms. Must be measured in M0 | https://developers.cloudflare.com/workers/platform/limits/ | 2026-11-20 |

## 6. Render free web service

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Idle sleep | Spins down after "15 minutes without receiving any inbound traffic" | https://render.com/docs/free | 2026-11-20 |
| Documented wake time | "This process takes about one minute." | https://render.com/docs/free | 2026-11-20 |
| RAM / CPU | Free: 512 MB RAM, 0.1 CPU | https://render.com/pricing | 2026-11-20 |
| Monthly hours | 750 free instance hours per workspace per calendar month. When they run out, all free web services are suspended until next month | https://render.com/docs/free | 2026-11-20 |
| Bandwidth | Hobby workspace ($0 + compute): 5 GB of bandwidth included. Without a payment method, going over suspends free services for the rest of the month. Going over build minutes disables new builds | https://render.com/pricing ; https://render.com/docs/free | 2026-11-20 |
| Other limits | No SSH or shell, no persistent disk, one instance, ephemeral filesystem, may restart at any time. Free Postgres expires after 30 days (not used here) | https://render.com/docs/free | 2026-11-20 |
| Card at signup / for free service | Not required by any Render doc. "This tutorial uses free Render resources. No payment is required." "Signing up is fast and free." | https://render.com/docs/your-first-deploy | 2026-11-20 |
| Card caveat | Terms: "Render or its payment processor may place a temporary authorization hold of up to one U.S. dollar ($1.00)" to verify a payment method. A payment method on file is required only for "paid aspects of the Service". **Reports that free signups are sometimes asked for a card are forum-only: not confirmed** | https://render.com/terms | 2026-11-20 |

## 7. Other free Python hosts

| Host | Card requirement | Sleep behaviour | RAM | Monthly limit | Verdict | Source URL | Date read |
|---|---|---|---|---|---|---|---|
| Railway Free plan | Not required (trial: one-time $5 for 30 days, then Free) | Free services can sleep when idle; the trial page says they sleep after roughly 5-10 minutes without outbound traffic and wake on the next request | 0.5 GB RAM, 1 vCPU per service, 3 services per project | $1 of usage a month. At $0.000231/GB-min, 0.5 GB of RAM alone uses $1 in about 144 awake hours (my calculation). Services stop when the $1 runs out | Passes no-card. The tight credit makes it a fallback, not a primary | https://docs.railway.com/reference/pricing/plans ; https://docs.railway.com/reference/pricing/free-trial | 2026-11-20 |
| Vercel Hobby (Python functions) | Card entry is documented only for upgrading to Pro. **"No card for Hobby" is not stated outright: not confirmed** | Serverless, so no idle server. Over a Hobby limit, the feature waits until 30 days have passed | Not listed on the Hobby page. 360 GB-hrs provisioned memory and 4 CPU-hrs a month included | 1 M invocations, 100 GB transfer. Functions max 300 s. Python ASGI/WSGI GA, with streaming responses supported | Plausible fallback. Free usage can pause | https://vercel.com/docs/plans/hobby ; https://vercel.com/docs/functions/runtimes/python | 2026-11-20 |
| PythonAnywhere Beginner | Not stated on the pricing page | Web app has a 1-month expiry | Not stated. 512 MB disk, 100 CPU-seconds, 1 web worker | Outbound HTTP(S) only to allowlisted sites. `api.anthropic.com` is listed, but only `console.neon.tech` is (not the database hosts). ASGI is beta and free support is not committed | Not realistic: no ASGI streaming, no Postgres to Neon | https://www.pythonanywhere.com/pricing/ ; https://help.pythonanywhere.com/pages/FreeAccountsFeatures/ ; https://www.pythonanywhere.com/whitelist/ ; https://help.pythonanywhere.com/pages/ASGICommandLine/ | 2026-11-20 |
| Hugging Face Spaces | No card for static Spaces | Free hardware sleeps after an unstated idle period | CPU Basic 2 vCPU / 16 GB | "Gradio and Docker Spaces run on compute and require a paid plan to create". Free accounts may host 2 ZeroGPU Gradio Spaces only | **Fails** for a Python API at zero spend | https://huggingface.co/docs/hub/spaces-overview ; https://huggingface.co/docs/hub/spaces-zerogpu | 2026-11-20 |
| Koyeb | "We require a credit card to prevent fraud and abuse" ($29 pre-authorisation hold) | Free instance scales to zero after 1 hour without traffic | 512 MB, 0.1 vCPU, 2 GB SSD, one per organisation | — | **Fails** no-card | https://www.koyeb.com/docs/faqs/pricing ; https://www.koyeb.com/docs/reference/instances | 2026-11-20 |
| Fly.io | Trial without a card. After it, "you'll need to add a credit card". "All organizations ... require a credit card on file" | — | — | "New organizations don't have a free tier or a monthly free usage allowance" | **Fails** | https://docs.fly.io/about/pricing | 2026-11-20 |
| Google Cloud Run | "A Google Cloud billing account is required to access the Google Cloud Free Tier". Free trial signup needs a card or other payment method | Scales to zero | — | 2 M requests, 180,000 vCPU-s, 360,000 GB-s a month | **Fails** | https://docs.cloud.google.com/free/docs/free-cloud-features | 2026-11-20 |

## 8. Neon free plan

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Price / term | $0. "permanent (not a trial)" | https://neon.com/pricing | 2026-11-20 |
| Storage | 1 GB per project, 20 GB across the account | https://neon.com/docs/introduction/plans ; https://neon.com/pricing | 2026-11-20 |
| Compute | 100 CU-hours per project a month (about 400 hours at 0.25 CU). Autoscaling up to 2 CU (8 GB RAM). Up to 100 projects. When used up, compute is suspended until the next billing period and connections fail with SQLSTATE 53000 | https://neon.com/docs/introduction/plans | 2026-11-20 |
| Egress | 5 GB per project a month | https://neon.com/docs/introduction/plans | 2026-11-20 |
| Autosuspend | Scales to zero after 5 minutes idle. "Free plan users cannot disable it" | https://neon.com/docs/introduction/scale-to-zero | 2026-11-20 |
| Cold start | Reactivates "within a few hundred milliseconds" (documented, not measured) | https://neon.com/docs/introduction/scale-to-zero | 2026-11-20 |
| pgvector | "pgvector is available on every Neon plan with no add-on or paid tier required." `CREATE EXTENSION IF NOT EXISTS vector;` per database | https://neon.com/docs/extensions/pgvector | 2026-11-20 |
| Connections | `max_connections` 112 at 0.25 CU (105 usable). PgBouncer pooling in transaction mode, up to 10,000 client connections, via the `-pooler` hostname. Pooled mode does not support `SET`, `LISTEN/NOTIFY`, SQL `PREPARE`, temp tables or session advisory locks. Use direct connections for migrations and `pg_dump` | https://neon.com/docs/connect/connection-pooling | 2026-11-20 |
| Serverless driver | `@neondatabase/serverless` (HTTP or WebSocket), JavaScript/TypeScript only, supports Cloudflare Workers. No Python equivalent is documented | https://neon.com/docs/serverless/serverless-driver | 2026-11-20 |
| Card | "The Free plan is permanent, not a trial, and doesn't require a credit card." A card is needed only for prepaid AI Gateway credits | https://neon.com/pricing | 2026-11-20 |

## 9. Signup card requirement, provider by provider

| Provider | Card at signup or for the free tier? | Source URL | Date read |
|---|---|---|---|
| Cloudflare | No: "Start building for free — no credit card required." Workers Free is the default plan. (Forum reports say Zero Trust asks for a card. Not used here; not confirmed) | https://www.cloudflare.com/plans/ ; https://developers.cloudflare.com/workers/platform/pricing/ | 2026-11-20 |
| Render | No by every Render doc ("No payment is required"). Terms allow a $1 verification hold when a card is added. A required card on some free signups is forum-only and not confirmed | https://render.com/docs/your-first-deploy ; https://render.com/terms | 2026-11-20 |
| Neon | No: "doesn't require a credit card" | https://neon.com/pricing | 2026-11-20 |

## 10. GitHub Actions for a public repository

| Fact | Value | Source URL | Date read |
|---|---|---|---|
| Public repo, standard GitHub-hosted runners | Free, with no minute cap: "Standard GitHub-hosted runners in public repositories" "remains free independently" | https://docs.github.com/en/billing/concepts/product-billing/github-actions | 2026-11-20 |
| Exceptions | "Larger runners are billed for public repositories" and need a payment method. Self-hosted runners stay free | https://docs.github.com/en/billing/concepts/product-billing/github-actions | 2026-11-20 |
| Private repos (for reference) | GitHub Free includes $12 of compute a month (about 2,000 Linux minutes, my calculation). Without a card, usage is blocked after that | https://docs.github.com/en/billing/concepts/product-billing/github-actions | 2026-11-20 |

## Contradictions with plan.md

This section compares the note with plan.md as it stood on 2026-11-20. The plan has changed since.

1. **Section 10, "Static pages: Cloudflare Pages".** Cloudflare now says "Start new projects with Workers" and "use Workers instead of Pages". Pages still works but gets no new features. Use Workers static assets with the edge-guard Worker in the same project (https://developers.cloudflare.com/pages/ ; https://developers.cloudflare.com/workers/best-practices/workers-best-practices/).
2. **Section 10, "a Cloudflare Worker in front ... The pages open instantly".** True only if asset requests skip the Worker. Assets routed through the Worker (`run_worker_first`) count toward 100,000 a day and get 429 once over it on Free (https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/).
3. **Section 10, "All on Cloudflare: ... Python support on Workers to verify".** It is now settled: Python Workers went GA on 2026-09-21 (https://blog.cloudflare.com/python-workers-ga/). The 10 ms CPU figure is correct. Plan wording that treats Python Workers as unproven is out of date; whether a streamed Claude call fits under 10 ms is still open.
4. **Section 10, "Another free Python host ... candidates are to verify".** Most common candidates fail. Hugging Face Docker/Gradio Spaces need a paid plan, Koyeb needs a card, Fly.io has no free tier and needs a card, Cloud Run needs a billing account. Only Railway Free and Vercel Hobby remain (section 7 above).
5. **Section 7, spend counter (implied store).** The plan names no store, but KV cannot be the counter: 1,000 writes a day, 1 write a second per key, eventually consistent, and no atomic operations (https://developers.cloudflare.com/kv/platform/limits/ ; https://developers.cloudflare.com/kv/concepts/how-kv-works/). Use a Durable Object or D1.
6. **Section 10, "Render ... about a minute to wake".** Matches Render's docs. The plan omits Render's 512 MB / 0.1 CPU size, the 750-hour monthly cap and the 5 GB monthly bandwidth. Without a card, going over bandwidth suspends the service for the rest of the month (https://render.com/pricing ; https://render.com/docs/free). This tightens spike question 4 (RAM).

Confirmed as written in plan.md: Workers 100,000 requests/day and 10 ms CPU; Workers AI 10,000 neurons/day including embedding (bge-base-en-v1.5, bge-m3) and speech models (https://developers.cloudflare.com/workers-ai/platform/pricing/); Render 15-minute sleep; Neon pgvector; Netlify pauses every project once Free credits run out (https://docs.netlify.com/manage/accounts-and-billing/billing/billing-for-credit-based-plans/how-credits-work/); Vercel Hobby waits 30 days once a limit is hit (https://vercel.com/docs/plans/hobby).

## Providers that fail the no-card rule

- **Koyeb:** card required ("We require a credit card to prevent fraud and abuse") (https://www.koyeb.com/docs/faqs/pricing).
- **Fly.io:** no free tier; card required after the trial (https://docs.fly.io/about/pricing).
- **Google Cloud Run:** billing account required for the Free Tier; card required for the trial (https://docs.cloud.google.com/free/docs/free-cloud-features).
- **Hugging Face Spaces (Docker/Gradio):** paid plan required, which fails zero spend even before any card question (https://huggingface.co/docs/hub/spaces-overview).
- **Watch, not failed:** Render. No doc requires a card, but its terms allow verification holds and forum users report card prompts (https://render.com/terms). The M0 signup settles it.
