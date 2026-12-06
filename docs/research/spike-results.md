# Spike results of M0

Milestone: M0 ([M0 cut](../cuts/m0.md)).

This note holds the result of each spike of M0. Every check has pass or fail against a criterion that the owner set before the run. Each slice adds its own section when its run is done. M0-3 starts the note, and M0-9 completes it.

| Slice | Section |
|---|---|
| M0-3 | [M0-3. Hello endpoint and cold start](#m0-3-hello-endpoint-and-cold-start) |
| M0-4 to M0-8 | [The other spikes of M0](#the-other-spikes-of-m0), not yet run |

## M0-3. Hello endpoint and cold start

Spec: [M0-3. Hello endpoint and cold start](../specs/m0-3-hello-endpoint-and-cold-start.md).

The owner set the pass or fail criteria on 2026-12-05, before the run. They are in section 6 of the spec. No criterion and no limit changed after the run.

The spike answers two questions of [plan.md](../../plan.md) section 10: how long the backend takes to wake, and whether the Python service fits the memory of the free host. It measures the two paths of the [hosting candidates](../opening-decisions/hosting-candidates.md).

| Path | What a request meets |
|---|---|
| Path 1 | A pass-through Worker at Cloudflare, and behind it the hello service on a Render Free web service |
| Path 2 | The hello service in a Python Worker at Cloudflare |

### The result in short

- **Path 1: five checks pass and one fails.** The wake time fails. One of the 10 valid cold runs took 61.7 seconds, and the limit is 60 seconds. The median wake time is 47.7 seconds.
- **Path 2: all five checks pass.** The slowest request after the idle time took 1.1 seconds, and the limit is 3 seconds. Seven of the 10 attempts hit a new instance.
- **No check is without a result.**
- **Two dashboard readings of path 2 are higher than the free limits of Cloudflare**, and no request failed. The section [Facts from provider pages, against what was seen](#facts-from-provider-pages-against-what-was-seen) holds them, and it does not judge them.
- **The fail stays as measured.** A fail removes no path by itself. The owner decides what it means for the stack, from a decision brief. This note records the measurement only.

### The run

| Item | Value |
|---|---|
| Date of the run | 2026-12-06. The script started at 02:44 UTC. The first request went out at 03:04 UTC and the last one at 06:12 UTC |
| Place of the measurement | The owner's laptop in Australia |
| Number of runs of the script | One. Before it, each deploy ran a short trial of the script against its own path, with no idle time. The last trial ended at about 02:15 UTC, and the results file holds no line of a trial |
| Attempts | 10 of at most 15. Each attempt came after an idle time of 20 minutes with no request to either path |
| Recorded requests | 60, one line each: 10 after the idle time and 20 in the warm burst, on each path |
| Python version of path 1 | 3.13.12 |
| Python version of path 2 | 3.14.2 (Pyodide) |
| Region of the Render service | Oregon (US West) |
| Instance type of the Render service | Free |
| Plan at Cloudflare | Workers Free |
| Accept header | The script sent `Accept: application/json`. The pass-through Worker forwards the Accept header, so Render got `Accept: application/json` |
| Connections | Each request opened a new connection. Each time therefore holds the DNS lookup, the TCP connect and the TLS handshake |

The spike code is in [`spikes/`](../../spikes/). The [README of the measurement script](../../spikes/measure/README.md) says what the script sends, what it records and how it judges a run.

### The checks of path 1

Render behind the pass-through Worker.

| Check | Criterion, set before the run | Result | What was measured |
|---|---|---|---|
| Card request | No card request while the owner creates the web service | **Pass** | The form showed no card field, and Render created the service with no card step (2026-12-06) |
| The imports | FastAPI, the Anthropic SDK and psycopg each report `ok` | **Pass** | All three report `ok` in each of the 30 hello answers |
| The number of runs | 10 valid cold runs inside 15 attempts | **Pass** | 10 valid cold runs in 10 attempts |
| The wake time | In every valid cold run, the whole hello answer arrives within 60 seconds of the request | **Fail** | Run 8 took 61,659.6 ms. The other nine runs took 46,717.5 ms to 52,461.8 ms |
| The Worker can wait | In every valid cold run, the first response is the hello answer with HTTP 200 | **Pass** | In all 10 runs the first response was the hello answer with HTTP 200 |
| RAM | In every valid cold run, `rss_bytes` is 268,435,456 bytes or less (256 MB) | **Pass** | 113,577,984 to 114,290,688 bytes in the 10 runs. The highest reading is less than 43% of the limit |

### The checks of path 2

The Python Worker.

| Check | Criterion, set before the run | Result | What was measured |
|---|---|---|---|
| Card request | No card request at the first deploy of a Worker | **Pass** | The first deploy of each Worker showed no card request (2026-12-06) |
| The imports | FastAPI and the Anthropic SDK each report `ok` | **Pass** | Both report `ok` in each of the 30 hello answers. The deploy bundled both libraries |
| The first request after idle | In every attempt, the whole hello answer arrives within 3 seconds of the request | **Pass** | The slowest of the 10 requests took 1,130.6 ms |
| The CPU limit | No request of the run gets Error 1102, the burst included | **Pass** | 0 of 30 requests got Error 1102 |
| RAM | No request of the run fails on the memory limit of 128 MB | **Pass** | 0 of 30 requests failed. The Cloudflare dashboard counted no invocation with the status "Exceeded Memory" |

**The pass of path 2 does not rest on old instances only.** Seven of the 10 attempts hit a new instance (`request_count` 1). The slowest of these seven took 1,130.6 ms. A new instance here is an isolate that answers its first hello request. That such a request is a cold start of the Python Worker is an inference, and seven requests are a small number.

### The times

A time is the milliseconds from the request until the whole hello answer.

| Path | Requests | Number | Median | Fastest | Slowest |
|---|---|---|---|---|---|
| Path 1 | Valid cold runs | 10 | 47,655.2 ms | 46,717.5 ms | 61,659.6 ms |
| Path 1 | Warm burst | 20 | 279.4 ms | 245.8 ms | 588.1 ms |
| Path 2 | Runs after the idle time | 10 | 860.9 ms | 132.0 ms | 1,130.6 ms |
| Path 2 | Warm burst | 20 | 110.2 ms | 93.8 ms | 797.7 ms |

The times have no pass or fail of their own. The two limits on a time are the wake time of path 1 and the first request after idle of path 2.

### Each run of path 1

Every run is a valid cold run: the hello answer has `request_count` 1, and its `uptime_s` is smaller than the seconds that the request took.

| Run | Hello answer after | `x-upstream-ms` | `uptime_s` | `rss_bytes` | Verdict |
|---|---|---|---|---|---|
| 1 | 47,395.9 ms | 47,246 | 38.153 | 114,176,000 | Pass |
| 2 | 47,746.8 ms | 47,522 | 38.38 | 114,040,832 | Pass |
| 3 | 47,647.5 ms | 47,283 | 36.131 | 113,922,048 | Pass |
| 4 | 46,717.5 ms | 46,527 | 35.773 | 114,098,176 | Pass |
| 5 | 47,662.8 ms | 47,536 | 37.762 | 113,676,288 | Pass |
| 6 | 52,461.8 ms | 52,281 | 39.516 | 114,290,688 | Pass |
| 7 | 47,440.4 ms | 47,270 | 37.648 | 113,577,984 | Pass |
| 8 | 61,659.6 ms | 61,545 | 40.196 | 113,950,720 | Fail (the wake time) |
| 9 | 47,677.1 ms | 47,552 | 36.586 | 114,163,712 | Pass |
| 10 | 47,368.8 ms | 47,242 | 37.973 | 113,995,776 | Pass |

- **What `x-upstream-ms` holds.** The milliseconds from the start of the request of the Worker to Render until the status and the headers of Render's answer arrive. The Worker adds it as a response header.
- **The share of the Render service in the wait.** In each run `x-upstream-ms` is more than 99% of the time until the hello answer. That span holds the wake of the Render service and the network between Cloudflare and Render, and the run cannot split the two. The rest is 115 ms to 365 ms: the Worker itself and the network between the laptop and Cloudflare.
- **`uptime_s`.** The hello service had run for 35.8 to 40.2 seconds when it gave its first answer. The summary of the script does not print this figure. The results file holds it.
- **In the warm burst** `x-upstream-ms` is 157 to 477.

### Each run of path 2

A run on path 2 counts with a new instance and with an old one, because an idle time does not force a new instance there.

| Run | Hello answer after | Instance | Verdict |
|---|---|---|---|
| 1 | 938.6 ms | New | Pass |
| 2 | 1,019.6 ms | New | Pass |
| 3 | 1,130.6 ms | New | Pass |
| 4 | 132.0 ms | Old | Pass |
| 5 | 148.6 ms | Old | Pass |
| 6 | 1,119.1 ms | New | Pass |
| 7 | 162.9 ms | Old | Pass |
| 8 | 1,110.5 ms | New | Pass |
| 9 | 783.2 ms | New | Pass |
| 10 | 584.6 ms | New | Pass |

- **New instances.** Seven attempts hit a new instance. Their requests took 584.6 ms to 1,130.6 ms.
- **Old instances.** Three attempts hit an instance that had answered an earlier attempt. Their requests took 132.0 ms to 162.9 ms. One instance answered attempts 3, 4 and 5, so it stayed over two idle times of 20 minutes.
- **The warm burst.** Four instances answered the 20 requests. Two requests hit a new instance and took 786.4 ms and 797.7 ms. The other 18 took 93.8 ms to 149.5 ms.
- **What "new" means here.** The hello service of path 2 makes `instance_id` and the start time at the first request of an isolate. A new instance is a hello answer with `request_count` 1.

### Figures with no pass or fail

The spec names five figures that are recorded with no pass or fail. The times and `x-upstream-ms` are above.

- **`rss_bytes` on path 1 after the warm burst:** 114,069,504 bytes. It is the reading of the last request of the burst. That is about 108.8 MB in the unit of the spec, where 256 MB is 268,435,456 bytes.
- **Attempts on path 2 that hit a new instance:** 7 of 10.
- **The memory figure of the Python Worker in the Cloudflare dashboard:** the Free plan shows one. The table below holds the reading.
- **The memory of the Render service in the Render dashboard:** not shown. The Metrics page of the Free service says that a paid plan is needed for memory and CPU usage. So the `rss_bytes` of the hello service is the only memory figure of path 1.

The reading of the Metrics page of the Python Worker, at about 23:38 UTC on 2026-12-06:

| Item of the Metrics page | Value |
|---|---|
| Time range | The last 24 hours, all deployed versions |
| Invocations | 43. The run sent 30 of them. The others came before the run, in the same time range |
| Memory usage, P50 | 150.61 MB |
| Memory usage, P90 | 150.8 MB |
| Memory usage, P99 | 150.81 MB |
| Memory usage, P999 | 150.81 MB |
| CPU time, P50 | 34.22 ms |
| CPU time, P90 | 39.64 ms |
| CPU time, P99 | 41.11 ms |
| Errors | 0 |
| Errors with the status "Exceeded Memory" | 0 |
| Errors with the status "Exceeded CPU Time Limits" | 0 |

The spec gives the memory figure no limit, because the baseline of the runtime is not known.

### Responses and runs that the script sets apart

The script sets some runs and some responses apart, and the summary counts them. This run had none of them.

| Kind | Number |
|---|---|
| A run of path 1 with no hello answer in 180 seconds ("no hello answer, not valid") | 0 |
| A run of path 1 that an earlier request of the same run woke ("woke in this run", not valid) | 0 |
| A run of path 1 on an instance that ran before the run ("warm, not valid") | 0 |
| A response that is no hello answer, on path 1 | 0 of 30 |
| A response that is no hello answer, on path 2 | 0 of 30 |
| A request with Error 1102 | 0 of 60 |

Cloudflare gives Error 1102 for the CPU limit and for the memory limit. With no Error 1102, no reading of the invocation status was needed to tell the two apart. The dashboard counted 0 for both.

### One more wake, outside the measurement run

The first public request through the pass-through Worker, at 02:13 UTC on 2026-12-06, also woke the Render service. It is not a run of the measurement, it decides no check, and the results file does not hold it.

| Item | Value |
|---|---|
| Time until the hello answer | 62.69 seconds |
| `x-upstream-ms` | 62,563 |
| First response | The hello answer with HTTP 200 |
| `request_count` | 1 |
| `uptime_s` | 37.669 |

So two of eleven observed wakes took more than 60 seconds. In both, the Worker waited and gave the hello answer with no error.

### The card results of this slice

| Step | Date | Card request |
|---|---|---|
| The Render web service, which is Render's first free resource | 2026-12-06 | No. The form showed no card field. Render created the service at US$0 a month with no card step. The assistant filled the form in the owner's signed-in browser |
| The first deploy of a Worker, the Python Worker of path 2 | 2026-12-06 | No |
| The deploy of the pass-through Worker | 2026-12-06 | No |

Nobody entered a card at any step. The [provider table](./provider-accounts.md) holds the card results of every provider.

### Facts from provider pages, against what was seen

The spec took its facts from the pages of the providers, read on 2026-12-04. This table gives each fact that a deploy or the run tested. Two facts are corrected: the place of the `.python-version` file and the `uv` that `pywrangler` needs. Three readings stay open, and this note does not judge them.

| Fact from a page, as the spec or the provider table holds it | What was seen | Verdict |
|---|---|---|
| Render: a Free instance has 0.1 CPU ([free instances](https://render.com/docs/free)) | The form of the new service gave 0.1 CPU, as the page does. The Metrics page of the service names a CPU limit of 0.15 CPU | Open. Two figures of the Render dashboard differ, and the slice did not find which one holds |
| Cloudflare, Workers Free: 10 ms of CPU time for each HTTP request ([limits](https://developers.cloudflare.com/workers/platform/limits/)) | The Metrics page gave a CPU time of 34.22 ms at P50 for the Python Worker. No invocation had the status "Exceeded CPU Time Limits", and no request got Error 1102 | Open. The reading is over the figure of the page, and nothing failed. See the first point below the table |
| Cloudflare: 128 MB of memory for each isolate ([limits](https://developers.cloudflare.com/workers/platform/limits/)) | The Metrics page gave a memory usage of 150.61 MB at P50 for the Python Worker. No invocation had the status "Exceeded Memory" | Open. The reading is over the figure of the page, and nothing failed. See the second point below the table |
| Render's page names a `.python-version` file at the root of the repository only (read on 2026-12-05) | Render read the file in the root directory of the service, which is a subfolder. The hello answer gave Python 3.13.12 | Wider than the page says |
| A Python Worker is deployed with `pywrangler`, which needs `uv` and Node ([Python Workers](https://developers.cloudflare.com/workers/languages/python/)) | `pywrangler` 1.17.9 needs `uv` 0.13.4 or later. The laptop had an older `uv`, so the spike carries a newer one as a development dependency | Narrower than the spec says |
| Render: about one minute for the start of a Free web service ([free instances](https://render.com/docs/free)) | 46.7 to 61.7 seconds in the 10 valid cold runs, with a median of 47.7 seconds | Confirmed |
| Render stops a Free web service after 15 minutes with no inbound traffic ([free instances](https://render.com/docs/free)) | After each idle time of 20 minutes, the request met a new instance | Consistent. The run tested idle times of 20 minutes only |
| Render shows a loading page to a browser while a service starts. The page does not say what another client gets ([free instances](https://render.com/docs/free)) | With `Accept: application/json`, through the Worker, every first response of a wake was the hello answer. No loading page and no error arrived | Gap filled, for this Accept header only |
| Cloudflare: no hard limit on the duration of a Worker that an HTTP request starts ([limits](https://developers.cloudflare.com/workers/platform/limits/)) | The pass-through Worker waited up to 61.5 seconds in the run, and 62.6 seconds outside it, with no error | Confirmed, up to that time |
| Render's page does not name the regions of a Free service ([regions](https://render.com/docs/regions)) | The form offered Oregon for a Free service | Gap filled |
| A Render service from a public Git URL has manual deploys only ([deploys](https://render.com/docs/deploys)) | The form showed Auto-Deploy as "On Commit". One push to the branch started no deploy | Confirmed, by one look after one push |
| Render's page does not say whether a Free service shows memory in the dashboard | It does not | Gap filled |
| Cloudflare's page does not say whether the Free plan shows the memory chart ([metrics](https://developers.cloudflare.com/workers/observability/metrics-and-analytics/)) | It does | Gap filled |
| Cloudflare's page says that a Python Worker supports FastAPI ([FastAPI in Python Workers](https://developers.cloudflare.com/workers/languages/python/packages/fastapi/)). No page confirms the Anthropic SDK | The deploy bundled both, and both import with `ok`. The Worker never calls the SDK | Confirmed for the import only |
| Cloudflare's page does not say how it chooses a default workers.dev subdomain ([workers.dev](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/)) | The account had no subdomain before the first deploy. The name that the spec gives was free, and it was set by hand. So Cloudflare chose no default | Still open |
| Cloudflare takes a snapshot of a Python Worker at deploy time, so a value made at import time can repeat in every isolate ([how Python Workers work](https://developers.cloudflare.com/workers/languages/python/how-python-workers-work/)) | See the third point below the table | Holds as far as it was checked |

1. **The CPU time.** The median invocation of the Python Worker used more than three times the 10 ms of the limits page, and none failed. The limits page says that an isolate has some flexibility for a Worker that runs over the limit now and then, and that a Worker that hits the limit all the time is stopped (read on 2026-12-07). The run does not show how far that flexibility goes. A hello request does less work than a request of Telmi's service will do. M0-4 measures a streamed Claude call against the same limit.
2. **The memory.** The metrics page says that the chart shows the memory of the V8 isolate at the time of each invocation, and that each isolate has a limit of 128 MB (read on 2026-12-07). The limits page says that the runtime lets the requests in flight complete and then makes a new isolate, when an isolate goes over the limit. The run does not show whether that happened. The check of the spec is a failed request, and no request failed.
3. **The snapshot.** Three things were seen. On the laptop, the local Workers runtime stopped a Worker that made a random value at import time, with an error that says such a value repeats across instances. On the laptop, a start time made at import time gave a wrong `uptime_s`, because the clock read zero there. At Cloudflare, two isolates of one deploy gave two different `instance_id` values, each with `request_count` 1. No deploy tested a value made at import time, so the repeat itself is still the statement of the page and of the error text.

### What the result does not prove

- **The hello service loads the libraries and uses none.** Telmi's service will use more memory and more CPU time under load. The limit of 256 MB keeps half of Render's 512 MB for that.
- **One run, on one day, from one place.** Ten wakes show a range. They do not show the slowest wake that Render can give.
- **No call to the Claude API.** The Anthropic SDK is loaded and never called. M0-4 makes the first call, with streaming.
- **The dashboard figures of Cloudflare cover 43 invocations**, and 13 of them are not from the run.
- **Path 2 has no memory reading of its own.** A Python Worker cannot read its resident memory, so `rss_bytes` is `null` there.

### How to check this note against the raw results

The raw results of the run are one tracked file beside the spike code: [`run-20261206T024405Z.jsonl`](../../spikes/measure/results/run-20261206T024405Z.jsonl). It holds one line for each of the 60 requests.

This command prints the summary again from the file. It sends no request, and it needs `uv`. It runs in `spikes/measure/`:

```bash
uv run python measure.py --summary results/run-20261206T024405Z.jsonl
```

- **In the summary:** the verdict of each run and of each check that the script judges, the times of the table "The times", `x-upstream-ms` and `rss_bytes` of each run of path 1, `rss_bytes` after the burst, the number of new instances and the count of responses that are no hello answer.
- **In the results file only:** `uptime_s`, `x-upstream-ms` in the burst, the time of each request, and which instance answered which request.
- **In neither:** the card results, the Python versions, the two dashboard readings, the wake outside the measurement run and the column "What was seen" of the table of provider facts. The script judges no card request and no dashboard figure, and a line of the results file does not hold the `python` field. These come from the deploys and from the dashboards, on 2026-12-06. Each Python version is the `python` field of the hello answers that the deploy checks read. Path 1 also pins its version in a tracked file.

The results file holds no IP address, no host name, no address of a path and no name of the laptop.

## The other spikes of M0

No other spike of M0 has a result yet. Each slice from M0-4 to M0-8 adds its section to this note when its run is done, and M0-9 completes the note.

The card results and the free limits of the providers are in the [provider table](./provider-accounts.md) of M0-2.
