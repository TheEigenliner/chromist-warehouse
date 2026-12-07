# The measurement script

Spike code of the slices M0-3 and M0-4. It is throwaway code. The specs are [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md) and [M0-4. Worker streams one answer](../../docs/specs/m0-4-worker-streams-one-answer.md).

The script has two commands. Each one runs a whole measurement, writes one line for each request and prints a summary with pass or fail for each check that it can judge.

| Command | Slice | What it measures |
|---|---|---|
| `measure.py` | M0-3 | The wake time of the hello services: the attempts after a long idle time, and the warm burst |
| `streams.py` | M0-4 | The stream routes of both paths: the timed stream, the Claude stream and the series on path 2 |

The script uses the standard library of Python only. It needs no secret, and it holds no key.

The first part of this page is the command of M0-3. [The stream measurement](#the-stream-measurement) is the command of M0-4.

## Run the measurement

The commands run in this folder. They need `uv`.

```bash
uv run python measure.py --path1 <address of the pass-through Worker> --path2 <address of the Python Worker>
```

An address is the part before `/hello`, with `http://` or `https://`. The script also runs with one address only.

| Argument | Default | Meaning |
|---|---|---|
| `--path1` | none | The address of path 1 |
| `--path2` | none | The address of path 2 |
| `--idle-minutes` | 20 | The idle time before each attempt |
| `--runs` | 10 | The number of valid cold runs on path 1 that ends the attempts |
| `--max-attempts` | 15 | The highest number of attempts |
| `--burst` | 20 | The number of requests in the warm burst to each path |
| `--results` | `results/run-<UTC time>.jsonl` | The new results file. The script never writes over a file |

With the defaults, a run takes between 3 hours 20 minutes and a little more than 5 hours.

- **One attempt.** The script waits the idle time with no request to either path. It then sends one `GET /hello` to path 1 and after that one to path 2.
- **A response that is not a hello answer.** After the idle time, the script asks the same path again every 2 seconds, for up to 180 seconds from the first request. The 2 seconds count from request to request. A response that took longer gets the next request at once. Each of these requests has its own line.
- **The end of the attempts.** The attempts stop at 10 valid cold runs on path 1, or after 15 attempts. With no address of path 1, the script makes every attempt.
- **The burst.** After the last attempt, the script sends 20 requests in a row to each path. It does not ask again in the burst.
- **Each request opens a new connection.** The times therefore hold the DNS lookup, the TCP connect and the TLS handshake, as the first request of a customer does.

### Keep the laptop awake

On macOS the script starts `caffeinate`, which stops the idle sleep until the script ends. A closed lid still sends the laptop to sleep, and `caffeinate` stops the system sleep on mains power only. So connect the charger and leave the lid open. On another system the script prints a warning and runs on.

### A trial before the long run

A wrong address costs hours, because the first request comes after the first idle time. This trial takes seconds:

```bash
uv run python measure.py --path1 <address> --path2 <address> --idle-minutes 0 --max-attempts 1 --burst 1 --results /tmp/trial.jsonl
```

Every line of the trial must show a hello answer. The trial wakes the Render service. The first idle time of the long run is longer than the 15 minutes after which Render stops a free service.

## The results file

One line for each request, as JSON.

| Field | Meaning |
|---|---|
| `time` | The time of the request, in UTC |
| `phase` | `after-idle` or `burst` |
| `attempt` | The number of the attempt. `null` in the burst |
| `request` | After the idle time: 1 for the first request of the run, and 2 or more when the script asked again. In the burst: the number of the request |
| `path` | `path-1` or `path-2` |
| `status` | The HTTP status, or `null` with no response |
| `kind` | What the response was. See the next table |
| `hello` | Whether the body is a hello answer of this path |
| `cf_error` | The code of an error of Cloudflare, or `null` |
| `first_response_ms` | The milliseconds from this request until the status and the headers arrived |
| `request_ms` | The milliseconds from this request until its end: the whole body, or the failure |
| `hello_ms` | The milliseconds from the first request of the run until the whole hello answer. `null` when this response is not a hello answer |
| `x_upstream_ms` | The value of the header `x-upstream-ms`, or `null` |
| `instance_id`, `request_count`, `uptime_s`, `rss_bytes`, `imports` | The fields of the hello answer, or `null` |

The file holds no other response header, no part of another body, no address of a path and no name of the laptop. An error page of Cloudflare can show the address of the caller, so the script keeps the code of the error and drops the page.

| `kind` | Meaning |
|---|---|
| `hello` | HTTP 200 with the hello contract, and the `path` of this path |
| `timeout` | No whole response inside the time of the run |
| `refused` | The connection was refused |
| `tls-error` | The TLS handshake failed |
| `no-response` | Another failure of the connection |
| `error-1102` | An error of Cloudflare with the code 1102 |
| `cloudflare-error` | An error of Cloudflare with another code |
| `error-status` | A status of 400 or more with no code of Cloudflare |
| `html-page` | A status under 400 with an HTML body, such as a loading page |
| `other-body` | A status under 400 with another body |

The script asks for JSON (`Accept: application/json`). Cloudflare then gives its errors as JSON with the fields `cloudflare_error` and `error_code` ([error responses](https://developers.cloudflare.com/fundamentals/reference/error-responses/), read on 2026-12-05). That page does not say whether a workers.dev address does the same. So the script also reads the code in two text forms: `error code: 1102`, and an HTML page with `Error 1102`.

## The summary

The script prints the summary after the burst. This command makes it again from a results file, with no request:

```bash
uv run python measure.py --summary results/<file>
```

Give `--runs` again when the run did not use the default.

- **A run of path 1** is a valid cold run when its hello answer has `request_count` 1 and an `uptime_s` smaller than `hello_ms` in seconds. Any other run is not valid, and the summary says why:

  | Row of the summary | What happened |
  |---|---|
  | "warm, not valid" | The instance ran before the run |
  | "woke in this run with request_count 2, not valid" | The instance is younger than the run, and the hello answer is not its first. An earlier request of the run woke it, and that answer did not arrive |
  | "no hello answer, not valid" | No hello answer inside the 180 seconds |

- **The verdict of a valid cold run** is pass, or fail with the checks that it broke.
- **A check of path 1** fails on one valid cold run that breaks it. It passes with 10 valid cold runs that hold it. With fewer runs and no broken limit it has no result.
- **A run of path 2** counts with a new instance and with an old one.

| Check | Path | Limit |
|---|---|---|
| The imports | 1 and 2 | Each planned library reports `ok` in every hello answer |
| The number of runs | 1 | 10 valid cold runs |
| The wake time | 1 | 60 seconds |
| The Worker can wait | 1 | The first response is the hello answer with HTTP 200 |
| RAM | 1 | 268,435,456 bytes, and a reading in every valid cold run |
| The first request after idle | 2 | 3 seconds |
| The CPU limit | 2 | No Error 1102, the burst included |
| RAM | 2 | No Error 1102 |

Cloudflare gives Error 1102 for the CPU limit and for the memory limit ([Workers errors](https://developers.cloudflare.com/workers/observability/errors/), read on 2026-12-05). The response does not say which limit it was. So one Error 1102 fails the CPU check and leaves the RAM check of path 2 with no result. The dashboard of Cloudflare shows which limit it was.

For each path the summary also counts the responses that are no hello answer, by their `kind`. Such a response on path 2 fails no check when the hello answer still arrives inside 3 seconds, so the count is the place to see it.

The script judges no card request and no dashboard figure.

## The run of M0-3

The slice tracks the results file of its one measurement run, of 2026-12-06: `results/run-20261206T024405Z.jsonl`. The [spike-results note](../../docs/research/spike-results.md) gives its figures, each with pass or fail. This command prints the summary of that run again:

```bash
uv run python measure.py --summary results/run-20261206T024405Z.jsonl
```

## The stream measurement

The second command, of slice M0-4. It calls the stream routes of both paths and records each event with the time of its arrival. Buffering then shows as events that arrive together.

**A call to the Claude stream costs real API spend.** Each request to `GET /stream/claude` of a deployed unit with a key makes one call to the Claude API. [The call limit](#the-call-limit) is the guard of that spend.

### Run the stream measurement

```bash
uv run python streams.py --path1 <address of the pass-through Worker> --path2 <address of the Python Worker>
```

An address is the part before `/stream/timed`, with `http://` or `https://`. The script also runs with one address only.

One run has these steps, in this order:

| Step | `step` in a line | Path 1 | Path 2 |
|---|---|---|---|
| The wake | `wake` | One `GET /hello`, with up to 180 seconds for the hello answer | None |
| The timed stream | `timed` | 10 requests to `GET /stream/timed` | 10 requests |
| The timed stream with gzip asked | `timed-gzip` | 10 requests with `Accept-Encoding: gzip` | 10 requests |
| The Claude stream | `claude` | 20 calls to `GET /stream/claude`, one every 5 seconds | 20 calls |
| The series | `series` | None | 100 calls to `GET /stream/claude`, one every 2 seconds |

Each step goes to path 1 first and then to path 2. With the defaults, a run takes 10 to 15 minutes after the wake.

- **The pace.** The seconds count from the start of one call to the start of the next. A call that takes longer gets the next call at once. Each request ends before the next one starts, so no two are open at the same time.
- **The wake.** The script sends one `GET /hello` to path 1 and does not ask again. With no hello answer inside 180 seconds, the run stops there: it sends no request to a stream route, it prints the summary of that one line, and the command ends with the code 1. The spec measures both paths warm, and it does not say what a failed wake means for the run. This stop is a choice of the script.
- **Each request opens a new connection**, as in the command of M0-3.
- **What the script sends.** A `GET` with no body. A stream request has `Accept: text/event-stream`, and without gzip it has `Accept-Encoding: identity`. The wake has `Accept: application/json`, as in M0-3.
- **One request has 60 seconds.** A stream request that is not at its end after 60 seconds is a `timeout`. The spec sets no such limit. A timed stream takes 5 seconds, and the answer of the model is short.
- **No second try.** A request that fails gets no second request. So a failure is one recorded failure, and a call is never made twice.
- **The laptop stays awake** as in the command of M0-3.

| Argument | Default | Meaning |
|---|---|---|
| `--path1` | none | The address of path 1 |
| `--path2` | none | The address of path 2 |
| `--timed` | 10 | The number of timed streams to each path |
| `--gzip` | 10 | The number of timed streams with gzip asked, to each path |
| `--claude` | 20 | The number of calls to the Claude stream on each path |
| `--series` | 100 | The number of calls in the series on path 2 |
| `--no-claude` | off | Leave out the Claude stream: no call of the 20 calls and none of the series |
| `--results` | `results/streams-<UTC time>.jsonl` | The new results file. The script never writes over a file |

No argument changes the pace of the calls, the time of the wake or the call limit.

### The call limit

One run sends 140 calls to the Claude stream at most: 20 on path 1, 20 on path 2 and 100 in the series. The limit is the fixed value `CLAUDE_CALL_LIMIT` in `record.py`, and `streams.py` holds the two guards that use it. No argument and no setting changes it.

The script has two guards, and each holds alone:

1. **The plan.** Before the results file exists and before the first request, the script counts the calls that the arguments ask for: the calls on each path that has an address, and the series when path 2 has an address. A plan of more than 140 calls is refused with the exit code 2, and no request goes out.
2. **The count.** Each request to the Claude stream first takes one call of a count that starts at zero. The count refuses call 141, whatever the steps of the run do. No plan that passes the first guard reaches it. If a fault of the script ever does, the run ends there with an error and no summary, and the lines so far stay in the results file.

The arguments can move calls between the steps. `--claude 70 --series 0` is a plan of 140 calls, and the script takes it. `--claude 21` with the other defaults is a plan of 142 calls, and the script refuses it.

The limit holds for one run. The script does not count the calls of another run, and the sessions count each live call outside a run (M0-4 spec, section 5).

### A trial with no call to the Claude API

```bash
uv run python streams.py --path1 <address> --path2 <address> --timed 1 --gzip 1 --no-claude --results /tmp/trial.jsonl
```

The trial sends the wake and four timed streams. It sends no request to `GET /stream/claude`, so it costs nothing. It takes about 20 seconds after the wake.

### The results file of a stream measurement

One line for each request, as JSON. A line of a stream request has these fields:

| Field | Meaning |
|---|---|
| `time` | The time of the request, in UTC |
| `step` | `wake`, `timed`, `timed-gzip`, `claude` or `series` |
| `path` | `path-1` or `path-2` |
| `request` | The number of the request in its step on its path, from 1 |
| `status` | The HTTP status, or `null` with no response |
| `kind` | What the response was. See the next table |
| `cf_error` | The code of an error of Cloudflare, or `null` |
| `content_type` | The media type of the header `Content-Type`, with no parameter: `text/event-stream`, `application/json`, `text/html` or `text/plain`. Another value is `other`. `null` when the response has no such header |
| `content_encoding` | The codings of the header `Content-Encoding`: `identity`, `gzip`, `deflate`, `br`, `zstd` or `compress`. Another value is `other`. `null` when the response has no such header |
| `x_upstream_ms` | The value of the header `x-upstream-ms`, or `null` |
| `first_response_ms` | The milliseconds from this request until the status and the headers arrived |
| `first_event_ms` | The milliseconds from this request until the first event arrived |
| `request_ms` | The milliseconds from this request until its end: the `end` event, the `error` event, the end of the body, or the failure |
| `events` | One entry for each event, in the order of arrival. See below |
| `end` | The fields of the `end` event, or `null`. The timed stream: `ticks`. The Claude stream: `stop_reason`, `deltas`, `input_tokens`, `output_tokens`, `model` and `client`. A field that the event does not have is `null` |
| `end_ms` | The milliseconds from this request until the `end` event arrived, or `null` |
| `error_type` | The `type` of an `error` event, or the `type` of the body of an `api-error` answer. Otherwise `null` |
| `api_status` | The HTTP status of the Claude API in the body of an `api-error` answer. Otherwise `null` |
| `first_text_ms` | The Claude stream: the milliseconds from this request until the first `delta` event that holds text. Otherwise `null` |
| `text_chars` | The Claude stream with HTTP 200: the number of characters of the text of all `delta` events. Otherwise `null` |

All times start before the connection opens, so they hold the DNS lookup, the TCP connect and the TLS handshake.

An entry of `events` has four fields:

| Field | Meaning |
|---|---|
| `name` | The name of the event: `tick`, `delta`, `end` or `error`. Another name is `other` |
| `i` | The number of the event, as the unit sent it. `null` for `end` and `error` |
| `unit_ms` | The milliseconds at the unit since its first event, as the unit sent them. `null` for `end` and `error` |
| `client_ms` | The milliseconds at the laptop since the first event of this response arrived |

- **The time of an event is the time of its arrival.** The script reads the body part by part. An event gets the time at which its last byte arrived. Events that arrive in one part have the same time.
- **With gzip asked, the script decodes the body as it arrives.** It gives each part to the decoder at once, so an event has the time of the part that completed it. When a hop compresses a stream and holds the bytes back, the events arrive together, and their times show it.
- **The script stops reading at the `end` event or the `error` event.**

| `kind` | Meaning |
|---|---|
| `stream` | HTTP 200, and the `end` event arrived |
| `error-event` | HTTP 200, and an `error` event arrived. The stream of the Claude API failed after its first event |
| `cut-short` | HTTP 200 and `text/event-stream`, and the body ended with no `end` event and no `error` event. Also a body that ended so after one event or more |
| `no-key` | HTTP 503 with `{"error": "no-key"}`. The unit has no key, and it made no call |
| `api-error` | HTTP 502 with `"error": "api-error"`. The Claude API refused the request, or it gave no answer |
| `over-size` | HTTP 200, and the body is longer than one megabyte with no `end` event |
| `other-encoding` | HTTP 200 with a content encoding that the script cannot decode |
| `timeout`, `refused`, `tls-error`, `no-response` | As in M0-3. A `timeout` after the status keeps the status and the events that arrived |
| `unreadable` | A response that the script cannot read, such as JSON that is nested too deep. The run goes on |
| `error-1102`, `cloudflare-error`, `error-status`, `html-page`, `other-body` | As in M0-3, for a response that is no stream |

**"Cut short".** A Worker that Cloudflare stops in the middle of a stream cannot give Error 1102: the status has gone out before. The spec expects that such a response ends early, and the script records it as `cut-short`. A response with HTTP 200 that is no stream at all, such as an HTML page, is `html-page` or `other-body`.

**Error 1102** is read as in M0-3, in the same three forms.

The line of the wake has other fields:

| Field | Meaning |
|---|---|
| `time`, `step`, `path`, `request` | As above. `step` is `wake`, `path` is `path-1` and `request` is 1 |
| `status`, `cf_error`, `content_type`, `content_encoding`, `x_upstream_ms`, `first_response_ms`, `request_ms` | As above |
| `kind` | `hello`, or a kind of M0-3 for a response that is no hello answer |
| `hello` | Whether the body is a hello answer of path 1, judged as in M0-3 |
| `request_count`, `uptime_s` | These two numbers of the hello answer, or `null`. An answer with `request_count` 1 and a small `uptime_s` shows that the request woke the service |

The wake line holds no other field of the hello answer: no `instance_id` and no `imports`.

#### What a line never holds

- The text of an answer. The script counts the characters and drops the text.
- An address, a host name or an IP address. `path` is `path-1` or `path-2`.
- A response header other than `Content-Type`, `Content-Encoding` and `x-upstream-ms`.
- A part of a body that is no event, such as an error page.

A results file becomes a public file. So nothing of a response goes into a line as it came:

| Value | What the script records |
|---|---|
| A number: `i`, `unit_ms`, `ticks`, `deltas`, the token counts, `request_count`, `uptime_s` | The number, when it is a plain number of 2^53 at most. Otherwise `null` |
| The name of an event, the media type, a content coding, `client` | The value, when it is one of the fixed lists above. Otherwise `other` |
| `stop_reason` | A stop reason of the Messages API, such as `end_turn` or `max_tokens`. Otherwise `other` |
| `model` | An id of the form `claude-` with small letters, digits and `-`, such as `claude-haiku-5-5`. Otherwise `other` |
| `error_type` | An error type of the Claude API, such as `overloaded_error`, or the class name of an error, such as `APIConnectionError`. It has letters and `_` only. Otherwise `other` |
| `api_status` | A number from 100 to 599. Otherwise `null` |

So a sentence, an address, a host name, an id of a request or a part of a key becomes `other` or `null`.

### The summary of a stream measurement

The script prints the summary after the last step. This command makes it again from a results file, with no request:

```bash
uv run python streams.py --summary results/<file>
```

The words of the criteria are those of the M0-4 spec, section 6.

- The **spread** of a stream is the milliseconds from its first event to its last event of the same name: `tick` for the timed stream, `delta` for the Claude stream. The spread at the client comes from `client_ms`. The spread at the unit is `unit_ms` of the last event.
- A **gap** is the milliseconds between two `tick` events that follow each other, at the client.
- A call to the Claude stream is a **valid run** when the spread at the unit is 500 ms or more.

The summary has these rows for each path:

| Row | What it gives |
|---|---|
| "the wake" | Path 1: the time until the hello answer, with `request_count` and `uptime_s`. Or "no hello answer", with the kind and the status |
| "the timed stream", one row for each run | Pass or fail, with the rules that the run broke: "the spread", "the gaps" and "the number of ticks". Then the spread at the client and the number of gaps of 100 ms or more. A run that is no whole stream also shows "cut short", or its kind and its status |
| "the timed stream with gzip asked", one row for each run | The same, for the runs with `Accept-Encoding: gzip` |
| "the Claude stream", one row for each of the 20 calls | "passes through", or "does not pass through" with each broken rule. Then "not buffered" with pass, fail or "not valid", and the two spreads with the share |
| "figures of the Claude stream" | For the calls that ended with their `end` event: the milliseconds until the first text and until the end, the number of `delta` events and the spread at the unit. Each has its median, its lowest and its highest value |
| "figures of the series" | The same figures, for the calls of the series on path 2 |
| "kinds of the answers" | For each step, the number of answers of each `kind` |
| "content encodings" | For each step, the number of responses with each content encoding. `none` is a response with no such header |
| "x-upstream-ms" | For each step, the number of requests with the header, and the median, the lowest and the highest value. Path 1 has the header |
| "token usage" | The number of calls that gave their usage, the input tokens, the output tokens and the spend. Only an `end` event carries the usage |
| "CPU, as enforced, the client part" | The number of requests that got Error 1102 and the number of responses that are cut short. See below |
| "CPU, as published" | A fixed text: the script cannot judge it |
| "checks" | Each check that the script can judge, with pass, fail or "no result" |

The last two rows of the summary hold the whole file: the number of calls to the Claude stream beside the call limit, and the token usage of both paths with the spend. The prices are those of the spec: US$0.10 for each million input tokens and US$0.50 for each million output tokens.

**The rules of a call that "passes through".** HTTP 200, the content type `text/event-stream`, one `delta` event or more, numbered 1, 2, 3 with no gap, the `end` event with `stop_reason` `end_turn`, and text that is not empty. The row names what a call broke:

| Text in the row | What happened |
|---|---|
| "cut short" | The response is `cut-short` |
| "error event" and a type | An `error` event arrived |
| "api-error" and a type | The unit answered HTTP 502 |
| A kind, such as "error-1102" or "timeout" | The response is no stream |
| "the content type" | The content type is not `text/event-stream` |
| "the order of the deltas" | A `delta` event is missing or out of order, or the stream has no `delta` event |
| "stop_reason" and a value | The stop reason is not `end_turn`, for example `max_tokens` |
| "no text" | No `delta` event held text |

**The checks.**

| Check | Path | Pass | Fail | No result |
|---|---|---|---|---|
| The SDK streams | 2 | One or more of the 20 calls end with the `end` event and `client` `sdk` | No call ends with `sdk`, and one or more end with `fetch` | No call ends with an `end` event |
| The timed stream is not buffered | 1 and 2 | 10 runs, and each has its 20 ticks, a spread at the client of 3,800 ms or more and 15 or more of the 19 gaps of 100 ms or more | One run that breaks a rule | Fewer than 10 runs, with no broken rule |
| The timed stream with gzip asked | 1 and 2 | The same rules, in 10 runs with gzip asked | One run that breaks a rule | Fewer than 10 runs, with no broken rule |
| The Claude stream passes through | 1 and 2 | 20 calls, and each holds every rule above | One call that breaks a rule | Fewer than 20 calls, with no broken rule |
| The Claude stream is not buffered | 1 and 2 | 20 calls with 10 or more valid runs, and in each valid run the spread at the client is 50% or more of the spread at the unit | 10 or more valid runs, and one of them under 50% | Fewer than 10 valid runs. Also fewer than 20 calls, with no valid run under 50% |

- **A timed run with no stream fails.** A request with fewer than two `tick` events has no spread, so it breaks the rule of the spread.
- **A timed run needs its 20 ticks.** The two rules of the spec count the 19 gaps of 20 ticks. A stream that is cut short after 17 ticks can hold both rules by its numbers. The script fails that run for "the number of ticks". This is a reading of the script, and the spec does not state it.
- **Fewer than 10 valid runs give "no result", also with a run under 50%.** The row then still names that run. The owner gets a decision brief (M0-4 spec, section 6).
- **A lowered count gives "no result".** A trial with `--timed 1` cannot pass a check that needs 10 runs. One broken rule still gives a fail.
- **The series decides no check here.** Its calls count for "CPU, as enforced" only, and their figures have no pass or fail.

**The two CPU checks.** The script cannot judge either of them alone.

- **"CPU, as enforced".** The summary gives the client part: the requests that got Error 1102 and the responses that are cut short. On path 1 it counts every request of the run. On path 2 it counts the 20 calls and the series. When another request of path 2 has a stop, a row of its own gives it. The dashboard of Cloudflare gives the third part: the invocations that it counts as stopped. It also says whether an Error 1102 was the CPU limit or the memory limit. An `error` event and an `api-error` answer are errors of the Claude API, and they are no stop.
- **"CPU, as published"** needs the CPU time of each invocation, which is on the dashboard of Cloudflare only.

The script judges no card request and no dashboard figure.

## The files

| File | What it holds |
|---|---|
| `measure.py` | The command of M0-3, its attempts, its burst and the step that keeps the laptop awake |
| `probe.py` | One `GET /hello`, and what the script records of the response |
| `summary.py` | The runs, the verdicts and the printed summary of a results file of M0-3 |
| `streams.py` | The command of M0-4: its steps, its pace and the call limit. **High-risk code (Money): the owner reads the call limit before the merge** |
| `stream_probe.py` | One request to a stream route, and what the script records of the answer |
| `stream_summary.py` | The verdicts, the figures and the printed summary of a results file of M0-4 |
| `record.py` | The names that a line of a results file uses, and the fixed value of the call limit |

## Run the checks

```bash
uv run pytest
```

The checks put a local stub server where a deployed unit will stand, and they read the results file. One check starts the hello service of path 1 from `../hello-render`, with no idle time: every run is then "warm, not valid", and the summary gives no wake time. The checks of `caffeinate` run on macOS only.

The checks of the stream measurement are in the files `tests/test_stream_*.py`. No check calls the real Claude API, and no check needs a key.

- **The lines, the run and the command** are checked against local stubs that play a path with its three routes.
- **The call limit** has its checks in `tests/test_stream_run.py` and `tests/test_stream_command.py`: a plan of 141 calls sends no request, a plan of 140 calls sends exactly 140, and the count stops call 141 when the plan check is taken away.
- **The summary** is fed with recorded lines that show pass, fail, "not valid", "cut short" and "no result".
- **The local units.** `tests/test_stream_local.py` starts the hello service of path 1 from `../hello-render` and the Python Worker of path 2 as real processes, with the [stub API](../stub-claude-api/README.md) at the base address of the Claude API. The Python Worker runs in a work copy outside the repository, as in its own checks, so the check needs `uv` and Node. The address of the stub and the stub key go to a unit on its command or in the environment of its process. The check first takes every `ANTHROPIC_` variable of the shell out of that environment.
- **The held stream.** The same file puts a test proxy before the hello service of path 1. The proxy reads the whole answer and only then sends it on. The script must judge that stream as buffered: both checks of the timed stream fail, and "the Claude stream is not buffered" fails.

All checks together take about two minutes.
