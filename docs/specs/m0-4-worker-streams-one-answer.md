# M0-4. Worker streams one answer

Slice: M0-4 ([M0 cut](../cuts/m0.md)).

Approved by the owner on 2026-12-07, with the time box and the pass or fail criteria of section 6, and with the high-risk mark of section 9.

The slice is a spike ([plan.md](../../plan.md) section 9). Its code is throwaway code. Its pass or fail criteria are set here, before the run. The owner made the decisions of this spec on 2026-12-07, from the decision briefs of the Brief step.

## 1. Observable result

One streamed Claude answer passes through the Worker. Buffering is recorded as pass or fail.

The result is recorded for each of the two paths of the [hosting candidates](../opening-decisions/hosting-candidates.md). The same run records the CPU time of a streamed call against the limit of 10 ms of Workers Free, with pass or fail.

## 2. Problem statement

A customer reads and hears Telmi's answer while it arrives. That works only when each piece of the answer reaches the browser at once. A hop between the model and the browser can hold the pieces back and deliver them together at the end. The customer then waits in silence, and the shop feels slow. Nobody has measured whether a hop of the planned stack does that.

The project has also made no call to the Claude API yet. M0-3 loaded the Anthropic SDK on both paths and never called it. Four facts are open for this slice:

- Spike question 2 of [plan.md](../../plan.md) section 10: whether a streamed answer passes through the Worker without buffering.
- The second open fact of the [hosting candidates](../opening-decisions/hosting-candidates.md): whether a streamed Claude call fits under the limit of 10 ms of CPU time of Workers Free.
- The third open fact there: whether the Anthropic SDK runs on a Python Worker. M0-3 proved the import only.
- An open reading of the [spike-results note](../research/spike-results.md): a hello request of the Python Worker read 34.22 ms of CPU time at P50, which is over the limit, and nothing failed.

The owner's hosting decision after the failed wake check of M0-3 waits for these results. A reviewer cannot yet see that a free stack can stream an answer.

## 3. Solution

Each of the two paths gets two stream endpoints. The first sends a timed stream: 20 small events, one every 250 ms, with no call to the Claude API. The second makes one fixed call to the Claude API and relays the text as it arrives. No caller can change that call.

A script on the owner's laptop calls both endpoints of both paths and records when each event arrives. Buffering then shows as events that arrive together. The script also sends a series of calls to the Python Worker, so that the run shows whether Cloudflare stops a Worker that is over the CPU limit. After the run, the CPU time of each invocation is read from the Cloudflare dashboard.

The public note then gives each check with pass or fail against the criteria of section 6, and the owner gets the decision brief on the hosting choice.

## 4. User stories

1. As the owner, I want one streamed Claude answer to pass through the pass-through Worker, so that I know the route of path 1 can stream.
2. As the owner, I want the same streamed answer from the Python Worker, so that path 2 has the same measurement.
3. As the owner, I want a timed stream with a known rhythm on each path, so that the buffering verdict does not depend on the speed of the model.
4. As the owner, I want the arrival time of each event recorded at the laptop, so that buffering shows as a number.
5. As the owner, I want each unit to stamp its events with its own clock, so that the real answer has a reference to compare with.
6. As the owner, I want the timed stream measured with compression asked, so that I know what a browser will get.
7. As the owner, I want the CPU time of each invocation read against 10 ms, so that I know whether the Python Worker fits the Free plan by its published limit.
8. As the owner, I want a series of calls on path 2, so that I see whether Cloudflare stops a Worker that is over the limit.
9. As the owner, I want a stream that Cloudflare cut short to be told apart from an error of the Claude API, so that a CPU stop is not counted as an API fault.
10. As the owner, I want to know whether the Anthropic SDK can stream from a Python Worker, so that the stack ADR rests on a measured fact.
11. As the owner, I want a fallback when the SDK cannot stream there, so that the other checks of path 2 still run.
12. As the owner, I want the request to the Claude API fixed in the unit, so that no caller chooses the prompt, the model or the token cap.
13. As the owner, I want a token cap and a call ceiling, so that the worst-case spend of the slice is known before the run.
14. As the owner, I want no hidden second call after a failure, so that every call to the Claude API is a recorded call.
15. As the owner, I want to place the API key myself in each provider's secret store, so that no agent and no repository file ever holds it.
16. As the owner, I want every local check to run against a stub of the Claude API, so that no key is needed on the laptop.
17. As the owner, I want a unit with no key to answer with a fixed error and to make no call, so that I can close the endpoint by removing the key.
18. As the owner, I want each unit to relay no header of the Claude API, so that no account id reaches a caller or a record.
19. As the owner, I want every pass or fail criterion fixed before the run, so that the result cannot bend the criterion.
20. As the owner, I want a card request at any step recorded, so that a provider fails before more work depends on it.
21. As the owner, I want the token usage of each call recorded, so that the note states the real spend of the slice.
22. As the owner, I want to see the text arrive piece by piece in my own terminal, so that I can accept the slice with my own eyes.
23. As the owner, I want to start the measurement with one command, so that the run costs me no time.
24. As the owner, I want a failed check to come to me as a decision brief, so that I decide what a fail means for the stack.
25. As a customer, I want Telmi's answer to appear while it is written, so that I do not wait in silence.
26. As a reviewer, I want to see the buffering result with its criteria and the date they were set, so that I know they came before the measurement.
27. As a reviewer, I want to see the CPU time of a streamed call against the published limit, so that I can judge the claim of a free stack.
28. As a reviewer, I want to read the spike code and the raw results, so that I can check the note against them.
29. As a reviewer, I want the cut file to show M0-4 as done, so that I know how far M0 is.

## 5. Implementation decisions

### The scope (owner, 2026-12-07)

- **Both paths.** The slice measures path 1 (Render behind the pass-through Worker) and path 2 (the Python Worker). Both are measured warm. M0-3 measured the wake of path 1.
- **The three units of M0-3, extended.** The hello service of path 1, the hello service of path 2 and the pass-through Worker each gain routes. The slice creates no new deployed unit and renames none, so the public addresses stay. The hello contract of M0-3 does not change.
- **Two units call the Claude API.** The hello service of path 1 and the hello service of path 2. The pass-through Worker calls only the Render service.
- **The first secret and the first spend of the project.** This slice makes the first call to the Claude API.

### The stream contract

Both hello services answer two new requests. Each answer is a stream of server-sent events: HTTP 200 with `Content-Type: text/event-stream` and `Cache-Control: no-store`. The units set no other header against buffering or compression, so the run shows what the platforms do.

**`GET /stream/timed`: the timed stream.** It makes no call to the Claude API and needs no key.

| Event | Data | When |
|---|---|---|
| `tick`, 20 times | `i`: 1 to 20. `unit_ms`: the milliseconds since the unit sent tick 1 | One every 250 ms |
| `end`, once | `ticks`: 20 | Right after tick 20 |

**`GET /stream/claude`: the Claude stream.** It makes the one request of the next section and relays each text delta as it arrives.

| Event | Data | When |
|---|---|---|
| `delta`, once for each text delta | `i`: the number of the delta, from 1. `unit_ms`: the milliseconds since the unit sent delta 1. `text`: the text of the delta | When the unit gets the delta |
| `end`, once | `stop_reason`, `deltas`, `input_tokens`, `output_tokens`, `model`, and `client`: `sdk` or `fetch` | After the last delta |
| `error`, at most once | `type`: the error type that the Claude API or the SDK names | When the stream of the API fails after the first event. No `end` follows |

- **A failure before the stream.** With no key, the unit answers HTTP 503 with the JSON body `{"error": "no-key"}` and makes no call. When the Claude API refuses the request, the unit answers HTTP 502 with `error`: `api-error`, the error type and the HTTP status of the API. Neither body holds any other text of the API.
- **Nothing of a request reaches the Claude API.** The two endpoints read no query string, no body and no header of the request. A request with a query string that is not empty gets HTTP 404, as `/hello` does in the pass-through Worker.
- **Nothing of the Claude API reaches a caller but the events above.** A unit relays no response header of the API and no id of a request, a message, a workspace or an organization. One header of the API carries the id of the workspace ([workspaces](https://platform.claude.com/docs/en/manage-claude/workspaces), read on 2026-12-07).
- **The units write no log line of their own.** No unit logs a header, a setting or a part of the key. The debug logging of the SDK stays off.

### The one request to the Claude API (owner, 2026-12-07)

| Item | Value |
|---|---|
| Model | `claude-haiku-5-5`, the default model of [plan.md](../../plan.md) section 7 |
| Thinking | `disabled` |
| Prompt | One message with the role `user`: "Count from 1 to 60 in words, one number on each line." |
| System prompt, tools, sampling parameters | None |
| `max_tokens` | 500. It was 300 until the first live call. It was then 400 until the second decision brief (see "The cap after the first live call") |
| Retries | None (`max_retries` 0). A failure is one recorded failure |
| Streaming | On |

- **Why thinking is off.** With thinking on, the stream of Haiku 5.5 starts with a thinking block that carries no text, and thinking tokens count toward `max_tokens` ([thinking](https://platform.claude.com/docs/en/build-with-claude/thinking), read on 2026-12-07). Haiku 5.5 accepts `disabled` at effort `high` or below, and its default effort is `medium`. Whether Telmi thinks is not decided here.
- **The worst case of one call.** About 30 input tokens and 500 output tokens. At US$0.10 and US$0.50 for each million tokens ([pricing](https://platform.claude.com/docs/en/about-claude/pricing), read on 2026-12-07) that is US$0.000253.
- **The cap after the first live call (owner, 2026-12-07).** The cap was 300 at first. The first live call ended with `stop_reason` `max_tokens` and 300 output tokens on both paths. So no call ended with `stop_reason` `end_turn`. The owner raised the cap to 400 from a decision brief. The prompt did not change. The brief estimated about 305 output tokens for the whole answer, from the number of characters of the cut answer. That estimate was wrong. The first call with the cap of 400 ended with `end_turn` and 365 output tokens, on path 2. That answer had 60 lines and 570 characters. The margin under the cap was then 35 tokens, under 10%. So the owner raised the cap to 500 from a second decision brief, on the same day. The margin under the cap is now 135 tokens.
- **The SDK.** Both units make the call with the Anthropic SDK of their lock file, with its async client and its streaming call. The note records the version of the SDK on each path.

### The ladder of path 2 (owner, 2026-12-07)

No page of Cloudflare says that the Anthropic SDK can make a request from a Python Worker. So path 2 has two rungs.

1. **The SDK.** The hello service of path 2 makes the call with the Anthropic SDK. The work on this rung has 90 minutes.
2. **The Worker's own `fetch`.** If the SDK gives no stream after those 90 minutes, the check "the SDK streams" is a fail. The unit then sends the same request to the Messages API with the `fetch` of the Workers runtime and reads the server-sent events itself. The other checks of path 2 run on this rung.

The `end` event names the rung in `client`. The fallback applies to path 2 only.

### The pass-through Worker

- **Three fixed routes.** It forwards `GET /hello`, `GET /stream/timed` and `GET /stream/claude` to the same path of the Render service. Every other path, every other method and every query string that is not empty gets HTTP 404, with no upstream request.
- **One fixed upstream.** The address of the Render service is a fixed setting of the Worker and not a secret. No part of a request chooses it.
- **It passes the body through.** It returns the status and the headers of the upstream answer and hands the body on as a stream. It reads no event and changes none.
- **As in M0-3.** It forwards the `Accept` header only, follows no redirect, makes one upstream request for each request, sets no timeout and adds `x-upstream-ms`.
- **It holds no key.** It never calls the Claude API.

### The key (owner, 2026-12-07)

The Claude API key lives in the secret store of each provider and nowhere else in this slice.

| Unit | Calls the Claude API | Where the key lives | Who places it |
|---|---|---|---|
| The hello service of path 1 | Yes | The environment variable `ANTHROPIC_API_KEY` of the Render service | The owner, in the owner's own browser |
| The hello service of path 2 | Yes | The Worker secret `ANTHROPIC_API_KEY` | The owner, in the owner's own terminal |
| The pass-through Worker | No | Nowhere | Nobody |
| The measurement script | No | Nowhere | Nobody |
| Every local run and every local check | No. They call the stub API | Nowhere | Nobody |

- **One key.** The same key goes into both stores. It is the one key of the limited workspace ([provider table](../research/provider-accounts.md)).
- **No secret file.** The slice creates no `.env` file and no `.dev.vars` file. No agent creates, reads or fills one.
- **The placement is the owner's step, and its own ticket.** It comes after the first deploy of both units with no key, and before the first live call. The assistant gives the owner the exact steps. The owner types or pastes the key, and no agent sees the screen or the terminal of that step.
- **How the stores take the key.** Render takes an environment variable on the Environment page of the service, and "Save and deploy" deploys the existing build with it ([environment variables](https://render.com/docs/configure-environment-variables), read on 2026-12-07). Cloudflare takes a secret with `wrangler secret put`, which asks for the value and deploys a new version of the Worker at once. A secret value is not visible in Wrangler or in the dashboard afterwards ([secrets](https://developers.cloudflare.com/workers/configuration/secrets/), [wrangler commands](https://developers.cloudflare.com/workers/wrangler/commands/workers/), read on 2026-12-07).
- **After the placement.** No agent opens the Render dashboard. Every step there is the owner's, each manual deploy included. No agent opens the page "Variables and Secrets" of a Worker. No agent runs a command that lists, prints or changes a secret of a Worker.
- **How a unit reads its settings.** Each unit reads two settings: the key, and an optional base address of the Claude API. A deployed unit has no base address, so it calls the real API. No tracked config and no deployed unit ever holds the base address setting: a deployed unit with that setting would send the key to another host.

### The guard of the spend (owner, 2026-12-07)

- **The fixed request.** It is the first guard: one call costs US$0.000253 at most.
- **The ceiling of the slice.** 300 calls to the Claude API, about US$0.076. That is 1.5% of the workspace spend limit of US$5 a month.
- **The planned calls.** 160: 20 on path 1, 20 on path 2, 100 in the series on path 2, and up to 20 for the deploy checks and the owner's Accept.
- **The script counts.** One measurement run sends 140 calls to the Claude stream at most, and the script refuses a run that would send more. The sessions count each live call outside the run.
- **The backstop.** The workspace spend limit. At that limit a request fails with HTTP 400 and the error type `invalid_request_error` ([rate limits](https://platform.claude.com/docs/en/api/rate-limits), read on 2026-12-07).
- **The key leaves after the Accept.** The owner removes the key from both units right after the Accept of the slice. Each unit then answers `no-key` and makes no call. A later run needs the key again, by the owner's hand.
- **No token in a header.** The endpoints have no shared token. A token would be a second secret, and the script on the laptop would hold it.

### The stream measurement

- **Where it runs.** On the owner's laptop, started with one command, as the measurement of M0-3. It needs no secret. It is a second command of the measurement script and leaves the command of M0-3 as it is.
- **One run, in this order.**

  | Step | Path 1 | Path 2 |
  |---|---|---|
  | The wake | One `GET /hello`, with up to 180 seconds for the hello answer | None |
  | The timed stream | 10 runs | 10 runs |
  | The timed stream with `Accept-Encoding: gzip` | 10 runs | 10 runs |
  | The Claude stream, one call every 5 seconds | 20 calls | 20 calls |
  | The series, one call every 2 seconds | None | 100 calls to the Claude stream |

  The script counts the seconds from the start of one call to the start of the next. A call that takes longer gets the next call at once. No two calls of the run are open at the same time.
- **What it records for each request.** The step, the path, the number of the request, the time, the HTTP status, the content type, the content encoding, `x-upstream-ms`, and for each event its name, `i`, `unit_ms` and the milliseconds at the client since the first event. For the Claude stream it also records the fields of the `end` event, the type of an `error` event, the milliseconds until the first text and until the end, and the number of characters of the text.
- **What it never records.** The text itself, an address, a host name, an IP address, any other response header, and anything of the key.
- **A stream that ends early.** A response with HTTP 200 that ends with no `end` event and no `error` event is "cut short". The script records it under that name.
- **Error 1102.** The script reads it as in M0-3.
- **The output.** One line for each request, in a file that the slice tracks as the raw results. The script prints a summary: for each path, each check of section 6 that it can judge, with pass, fail or no result, and the figures with no pass or fail.

### The CPU reading

- **Workers Logs go on.** Both Workers get the observability setting of their config. An invocation log then holds the CPU time of the invocation, and the Query Builder names the field `$workers.cpuTimeMs` ([query builder](https://developers.cloudflare.com/workers/observability/query-builder/), read on 2026-12-07). No page says whether Workers Free includes Workers Logs, so the first deploy shows it.
- **The reading.** After the run, one query for each Worker gives the CPU time, the path and the outcome of each invocation in the time of the run. Logs are kept for seven days, so the reading happens inside seven days of the run.
- **Who reads.** The session reads in the Browser pane when the owner is signed in to Cloudflare there, as in M0-3. Otherwise the owner reads. The session enters no password and changes no setting.
- **No raw log event.** The query returns the CPU time, the path and the outcome only. No agent opens a raw log event, because no page says which fields of a request an event holds.
- **The fallback.** If the Free plan gives no Workers Logs, the reading is the CPU chart of the Metrics page of the Worker, for a time range that holds the run. That chart mixes every route of the Worker, and the note says so.
- **The stops.** The same reading takes the number of invocations that the dashboard counts as stopped for the CPU limit and for the memory limit, and the memory figures of the Metrics page of the Python Worker.
- **What the reading never records.** An account id, an account email or a part of a dashboard address.

### The deploys and the order of the work

1. **The build on the laptop.** Each unit and the script are built and checked against the stub API. This step needs no account and no key.
2. **The first deploys, with no key.** The Workers are deployed as in M0-3, with the owner's sign-in of M0-3. The Render service has manual deploys, and the owner sets its branch to the slice's branch. Before the key exists, the owner can hand that step to the session, as in M0-3.
3. **The check of the closed state.** `GET /stream/claude` answers `no-key` on both paths. `GET /stream/timed` streams on both paths, and `unit_ms` of tick 20 is between 4,500 and 5,500 on each. If `unit_ms` does not move on a deployed unit, the session stops, and the owner gets a decision brief before the run.
4. **The key.** The owner places the key in both stores (see "The key").
5. **The first live call.** One call to the Claude stream on each path. If its `output_tokens` is over 450, the cap is too near, and the owner gets a decision brief before the run. The line is 50 tokens under the cap. It was 250 and then 350, and it moved with the cap each time.
6. **The measurement run and the CPU reading.**
7. **The note and the documents.**
8. **The review, the Accept, the removal of the key, and the merge.** After the owner removes the key, one request to each path shows `no-key`. That request makes no call to the Claude API. After the merge the owner sets the branch of the Render service back to `main`.

- **A stop rule for the local run.** A local unit gets the address of the stub API and a stub key that is not a secret from the command or the environment of the local run. If the local Workers runtime takes them from a `.dev.vars` file only, the session stops and reports.
- **A stop rule for a card.** No step enters a card. A card request stops the step and comes to the owner.

### Where the code and the results live

- **The spike code.** The top-level `spikes/` folder, as in M0-3. The stub API is test code there.
- **The raw results.** One tracked file beside the measurement script, as in M0-3.
- **The spike-results note.** The [spike-results note](../research/spike-results.md) gains the section of M0-4: each check of section 6 with pass or fail, the figures with no pass or fail, the date and the place of the run, the versions of the SDK, the rung of path 2, the source of the CPU reading and the real spend from the recorded usage.
- **What the note never holds.** What the note of M0-3 never holds, and also no key, no part of a key, and no id of a request, a message, a workspace or an organization.

### Documents that ride in this pull request

- The M0 cut: M0-4 becomes "done" in the last commit of the slice.
- The [provider table](../research/provider-accounts.md): the Anthropic row, the Cloudflare row and the Render row say where the key was placed for this slice, that Workers Logs are on, and that the owner removes the key after the Accept. The owner checks the changed rows.
- The spike-results note, with the section of M0-4.

## 6. Testing decisions

A good check here calls a unit from outside, as a customer's browser would, and reads only what the unit answers. It does not read how the unit is written.

**The seams.** Two seams, and both exist already.

- **The public HTTP address of each path.** The measurement script is the only caller of `GET /stream/timed`, `GET /stream/claude` and `GET /hello`. The same seam serves the local checks.
- **The Claude API behind each unit.** In a local check a stub API stands at the base address of the Claude API. The stub answers the Messages request with a recorded stream of server-sent events, with fixed gaps, and it keeps every request that it gets. No local check calls the real API.

**Checks before the deploy.** These run on the laptop and need no account and no key. The checks of M0-3 stay green.

| Case | Expected result |
|---|---|
| Each hello service, local: `GET /stream/timed` | 20 `tick` events and one `end` event. `unit_ms` of tick 20 is between 4,500 and 5,500 |
| Each hello service, local, against the stub: `GET /stream/claude` | The `delta` events carry the text of the stub in order. The `end` event carries the usage of the stub |
| The request that the stub got | Exactly the request of section 5: the model, `max_tokens`, thinking, the one message, streaming, and nothing else that changes the call. One request for one call |
| A unit with no key | HTTP 503 with `no-key`. The stub got no request |
| The stub answers with an error status | The unit answers HTTP 502 with `api-error`. The stub got one request, so no retry happened |
| The stub breaks its stream after some events | The unit sends an `error` event and no `end` event |
| A request with a query string, a body or headers that name another prompt, model or cap | The stub got the fixed request, or the unit answered HTTP 404 with no request to the stub |
| A response of a unit | It carries no header and no id of the stub's answer |
| The pass-through Worker, local: the three routes | The status and the body of the upstream, with `x-upstream-ms`. The events arrive spread out and not together |
| The pass-through Worker, local: another path, another method, a query string | HTTP 404, and no upstream request |
| The script against local units | It records each event with its time, and it judges a stream that a test proxy holds back as buffered |
| The summary of the script, fed with recorded lines | Pass, fail, "not valid", "cut short" and "no result", each from a line that shows it |
| The script, asked for more than 140 calls to the Claude stream | It refuses and sends no request |

**Time box (owner, 2026-12-07).** Two sessions for the build and the deploys, and one measurement run of about 20 minutes. A deploy on one path that is not live after 60 minutes of work stops and comes to the owner as a decision brief. The SDK on the Python Worker has 90 minutes of work (section 5).

**The words of the criteria.**

- The **spread** of a stream is the milliseconds from its first event to its last event of the same name: `tick` for the timed stream, `delta` for the Claude stream. The spread at the unit is the `unit_ms` of the last event. The spread at the client is what the script measures.
- A **gap** is the milliseconds between two `tick` events that follow each other, at the client. A timed stream has 19 gaps. The spread of the timed stream at the unit is 4,750 ms by design.
- A call to the Claude stream is a **valid run** when the spread at the unit is 500 ms or more.
- An invocation is **stopped** when the request gets Error 1102, when the response is cut short, or when the dashboard counts it as stopped for the CPU limit.

**Pass or fail criteria, path 1.** Render behind the pass-through Worker.

| Check | Pass | Fail |
|---|---|---|
| Card request | No step of the slice shows a card request at Render or at Cloudflare | Any card request. The owner enters no card, and the step stops |
| The timed stream is not buffered | In each of the 10 runs the spread at the client is 3,800 ms or more, and 15 or more of the 19 gaps are 100 ms or more | One run that breaks either rule |
| The timed stream with gzip asked | The same two rules, in each of the 10 runs with `Accept-Encoding: gzip` | One run that breaks either rule |
| The Claude stream passes through | Each of the 20 calls gives HTTP 200, `text/event-stream`, the `delta` events in order, the `end` event with `stop_reason` `end_turn`, and text that is not empty | One call that breaks a rule |
| The Claude stream is not buffered | In every valid run of the 20 calls, the spread at the client is 50% or more of the spread at the unit | One valid run under 50%. Fewer than 10 valid runs: the check has no result, and the owner gets a decision brief |
| CPU, as published | Each invocation of `GET /stream/claude` of the pass-through Worker in the run used 10 ms of CPU time or less | One invocation over 10 ms. The note then gives the median and the highest reading |
| CPU, as enforced | No invocation of the pass-through Worker is stopped in the run | One stopped invocation |

**Pass or fail criteria, path 2.** The Python Worker.

| Check | Pass | Fail |
|---|---|---|
| Card request | No step of the slice shows a card request at Cloudflare | Any card request. The owner enters no card, and the step stops |
| The SDK streams | The unit runs on the first rung in the measurement run, and one or more of its 20 calls end with the `end` event and `client` `sdk` | The SDK gives no stream after 90 minutes of work, so the unit runs on the second rung |
| The timed stream is not buffered | As on path 1 | As on path 1 |
| The timed stream with gzip asked | As on path 1 | As on path 1 |
| The Claude stream passes through | As on path 1, for the 20 calls | As on path 1 |
| The Claude stream is not buffered | As on path 1, for the 20 calls | As on path 1 |
| CPU, as published | Each invocation of `GET /stream/claude` in the run used 10 ms of CPU time or less | One invocation over 10 ms. The note then gives the median and the highest reading |
| CPU, as enforced | No invocation is stopped in the 20 calls and in the series of 100 calls | One stopped invocation |

**How the two CPU checks are read.**

- **The source of "CPU, as published".** Workers Logs, for each invocation. With the fallback of section 5 the check passes when P99 of the CPU chart is 10 ms or less. With no reading from either source the check has no result, and the owner gets a decision brief.
- **Error 1102 covers two limits.** Cloudflare gives Error 1102 for the CPU limit and for the memory limit. On one Error 1102 the reading of the dashboard says which limit it was. A stop for the memory limit does not fail a CPU check, and the note records it.
- **An error of the Claude API is not a stop.** A call that ends with an `error` event or with `api-error` fails "the Claude stream passes through". It fails no CPU check.
- **The series.** The 100 calls of the series decide "CPU, as enforced" only. Their other figures are recorded with no pass or fail.

**Figures that are recorded with no pass or fail.**

- For the Claude stream of each path: the milliseconds until the first text and until the end, the number of `delta` events and the spread at the unit, each with its median, its lowest and its highest value.
- The content encoding of each response, so the note shows whether a hop compressed the stream.
- `x-upstream-ms` of each request on path 1.
- The CPU time of the invocations of `GET /stream/timed` and of `GET /hello`, for each Worker.
- The memory figures of the Metrics page of the Python Worker. M0-3 read 150.61 MB at P50 against a limit of 128 MB.
- The token usage of each call, and the real spend of the slice from it.
- The number of calls of each kind that the sessions and the owner made outside the run.

**On a fail.** The measurement stays in the note with its fail. A fail removes no path by itself: the owner gets a decision brief, as the answer on the [hosting candidates](../opening-decisions/hosting-candidates.md) says. No criterion changes after the run. The slice closes when every check has a recorded result.

**The owner's Accept.** The owner runs one command in the owner's own terminal for each path and sees the text of the Claude stream arrive piece by piece. The owner also reads the note. These calls count toward the 20 calls outside the run.

**Reviews.** The review agent reads the diff when the last ticket is done. It checks the note against the raw results. Its security pass checks five things: that no request can change the call to the Claude API; that no unit relays or logs a header, an id or the key; that no tracked config holds the base address setting or a key; that the script cannot send more calls than its limit; and that no file of the diff is a secret file. For the documents it checks personal data, links to files outside the repository and the glossary terms.

## 7. Out of scope

- The hosting choice itself. It follows this slice, from a decision brief with the results of M0-3 and M0-4.
- A streamed call through a Render service that sleeps. M0-3 measured the wake.
- Tool use, the tool-use loop, prompt caching and the trace row. They start in M3.
- Telmi's system prompt, the persona rules and any answer inside the fiction. The prompt of this spike is a counting task.
- The spend counter, the visit limits and replay mode. The guard of this slice is the fixed request, the ceiling and the workspace limit.
- Turnstile, quotas and every other duty of the edge guard.
- A page in a browser that reads the stream, and Brotli compression. The script reads the stream, with and without gzip.
- A header or a setting against buffering or compression. It is an option for the decision brief after a failed buffering check.
- The GraphQL Analytics API of Cloudflare. It needs an API token, which is one more secret.
- Workers Paid. It needs a card.
- A second key, and a token that guards the stream endpoints.
- Neon, pgvector and the embedding source. They belong to M0-5.
- The Railway and Vercel fallbacks. They are tested only on a failure.
- Lint, format, tests in CI and the repo layout. They start in M1.
- The choice of the web framework, the Postgres driver and the language of the edge guard for the product. The choices of this spike bind nothing.

## 8. Further notes

- **The CPU check of path 2 can fail before the first stream.** A hello request of the Python Worker already read 34.22 ms at P50 in M0-3. So "CPU, as published" will probably fail on path 2. The finding is then the size of the overrun, and whether "CPU, as enforced" holds under the series. Cloudflare's page says that an isolate has some flexibility for a Worker that runs over the limit now and then, and that a Worker that hits the limit consistently is terminated ([limits](https://developers.cloudflare.com/workers/platform/limits/), read on 2026-12-07). It gives no figure for that flexibility.
- **A stream that is stopped may show no Error 1102.** The status of a streamed response has gone out before the limit can hit. This is an inference from how HTTP works, and no page states what a caller then sees. That is why the script records a response that is cut short.
- **The CPU chart can mislead.** Cloudflare's page says that higher quantiles of the chart may appear to exceed the limit with no invocation error ([metrics](https://developers.cloudflare.com/workers/observability/metrics-and-analytics/), read on 2026-12-07). The reading for each invocation is therefore the first source.
- **The token cap was too near.** The first estimate was 200 to 250 tokens for sixty numbers in words, with a cap of 300. Nobody had counted it. The first live call of 2026-12-07 used all 300 tokens on both paths. The cap then went to 400. The first call with that cap ended by itself with 365 output tokens, on path 2, so the margin was 35 tokens. The cap is now 500 (section 5). A call that ends with `stop_reason` `max_tokens` fails "the Claude stream passes through". The first live call after the change shows the real figure before the run.
- **A fast answer.** If Claude sends the whole answer in under 500 ms, a call is not a valid run. The timed stream still decides buffering, because its rhythm is fixed.
- **What the lock files show about the SDK on path 2.** The SDK sends its requests with `httpx2` ([Python SDK](https://platform.claude.com/docs/en/cli-sdks-libraries/sdks/python), read on 2026-12-07). The lock files of the Python Worker give `httpx2` one more package, `httpx2-jsfetch`, on the platform of a Python Worker only. Its name points to the `fetch` of the runtime. Nobody read its code, so this is a hint and not a fact. Whether a call works, and whether the body then arrives as a stream, is what the spike measures.
- **The clock of a Worker.** In a deployed Worker the clock does not advance while code runs. It advances only after input or output ([security model](https://developers.cloudflare.com/workers/reference/security-model/), [performance and timers](https://developers.cloudflare.com/workers/runtime-apis/performance/), read on 2026-12-07). In local development the clock advances in any case, so a local check cannot prove `unit_ms` for a deployed Worker. Each `delta` event follows input from the Claude API, so its `unit_ms` should move. No page says whether a wait of 250 ms moves the clock, so the first deploy checks `unit_ms` of the timed stream on path 2 (section 5). The two checks of the timed stream do not need `unit_ms`: they use the times at the client.
- **What the pages do not say.** No page of Cloudflare that was read names server-sent events, a streamed response from a Python Worker, or an HTTP client library for a Python Worker. Render's pages say nothing on server-sent events, on buffering or on a response timeout, and they list Brotli compression for a web service ([web services](https://render.com/docs/web-services), read on 2026-12-07). Render's page does not say whether a saved value of an environment variable is hidden. The wrangler page does not say whether `wrangler secret put` hides the typed value; it documents piped input.
- **A deploy after the placement.** No page that was read says whether a new deploy of a Worker keeps its secrets. The first deploy after the placement shows it: the Claude stream then answers, or it answers `no-key`.
- **What the result does not prove.** One short answer with no tool call is less work than a request of Telmi's service. A tool-use loop reads more events and makes more than one call, so its CPU time will be higher. The run is one run, on one day, from one place.
- **Thinking.** The spike turns thinking off. A product that leaves thinking on has a pause before the first text, and M5 measures that choice.
- **Compression.** A browser asks for compression, and the script can ask for gzip only. The note records the content encoding that each response had.
- **The names of the units.** The two hello services keep their public names, though they now stream. A new name is a new address and a new deploy.
- **The services stay up after the slice.** With no key, the Claude stream of each unit answers `no-key`. M0-9 decides when the spike services are deleted, and it records that the key is gone from both stores.
- **The status check of the pull request.** The repository has one status check from a code analysis app, as the pull request of M0-3 showed. A red check follows [plan.md](../../plan.md) section 9.3.
- **The implement sessions and the worktree.** As in M0-3, the owner decides at the first `/implement` where the sessions run.
- **Facts from provider pages.** Every fact above with a link was read on 2026-12-07. A fact that a deploy or the run contradicts is corrected in the spike-results note.

## 9. High-risk mark

Yes (owner, 2026-12-07). The slice touches two areas of [plan.md](../../plan.md) section 9.3.

| Area | What the slice touches |
|---|---|
| Money | Real API spend: the fixed request, the token cap, the call limit of the script and the ceiling of the slice |
| Privacy | A secret: the Claude API key in two provider stores, and how each unit reads it |

The area "A guard" joins when a ticket changes `.gitignore`, the Claude Code settings file or a file of the secret scan. Such a change needs the owner's approval first.

The owner reads these parts of the diff before the merge: the code of each unit that builds the request to the Claude API and reads the key, the code of the script that limits the calls, the config of both Workers, and the changed rows of the provider table. The review agent adds a security pass (section 6). The assistant merges only after the owner says that the owner read the diff.
