# The measurement script

Spike code of slice M0-3. It is throwaway code. The spec is [M0-3. Hello endpoint and cold start](../../docs/specs/m0-3-hello-endpoint-and-cold-start.md).

One command runs the whole measurement: the attempts after a long idle time, the warm burst and the summary. The script writes one line for each request and prints pass or fail for each check that it can judge. It uses the standard library of Python only, and it needs no secret.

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

## The files

| File | What it holds |
|---|---|
| `measure.py` | The command, the attempts, the burst and the step that keeps the laptop awake |
| `probe.py` | One `GET /hello`, and what the script records of the response |
| `summary.py` | The runs, the verdicts and the printed summary of a results file |
| `record.py` | The names that a line of the results file uses |

## Run the checks

```bash
uv run pytest
```

The checks put a local stub server where a deployed unit will stand, and they read the results file. One check starts the hello service of path 1 from `../hello-render`, with no idle time: every run is then "warm, not valid", and the summary gives no wake time. The check of `caffeinate` runs on macOS only.
