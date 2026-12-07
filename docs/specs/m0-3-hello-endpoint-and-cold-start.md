# M0-3. Hello endpoint and cold start

Slice: M0-3 ([M0 cut](../cuts/m0.md)).

Approved by the owner on 2026-12-05, with the time box and the pass or fail criteria of section 6.

The slice is a spike ([plan.md](../../plan.md) section 9). Its code is throwaway code. Its pass or fail criteria are set here, before the run.

## 1. Observable result

The wake time of the backend over several runs and its RAM figure are recorded, each with pass or fail.

## 2. Problem statement

The stack of [plan.md](../../plan.md) section 10 puts the Python backend on a free host that sleeps. A customer who arrives while the backend sleeps waits for it to wake. Nobody has measured that wait, and nobody has measured whether the Python service fits the memory of the free host. A reviewer cannot yet see whether the free stack is fast enough to use.

The owner chose two paths for the hosting spike ([Hosting candidates](../opening-decisions/hosting-candidates.md)). Neither path has a deployed service. Three facts are open for this slice:

- Spike question 1 of plan.md section 10: how long the backend takes to wake, measured several times, and whether the Worker can wait that long.
- Spike question 4: whether the Python service fits the free host's memory.
- The Render row of the [provider table](../research/provider-accounts.md): whether Render asks for a card at the first free resource.

## 3. Solution

Each path gets a small hello service with one endpoint. The hello service loads the libraries that Telmi's service will need, and it makes no call to any of them. A small Worker sits in front of the Render service, as the edge guard will. A script calls each path after a long idle time, ten times, and writes down each result. A public note then gives the wake time and the RAM figure of each path, each with pass or fail against the criteria of section 6.

## 4. User stories

1. As the owner, I want a hello service on a Render free web service, so that path 1 has something to measure.
2. As the owner, I want the same hello contract in a Python Worker, so that path 2 has the same measurement.
3. As the owner, I want a Worker in front of the Render service, so that the wake time is measured on the route that a customer's message will take.
4. As the owner, I want the hello service to load the planned libraries, so that the RAM figure and the wake time say something about Telmi's service.
5. As the owner, I want each library to report whether its import worked, so that a library that fails on one path is known by name.
6. As the owner, I want the wake time measured ten times, so that one lucky run or one unlucky run does not decide the result.
7. As the owner, I want proof for each run that the service was asleep, so that a warm run is never counted as a wake.
8. As the owner, I want to know whether the Worker returns the answer of a waking backend with no error, so that I know the edge guard can wait.
9. As the owner, I want the resident memory of the Render service measured against a limit, so that I know how much room the tool-use loop has.
10. As the owner, I want every pass or fail criterion fixed before the run, so that the result cannot bend the criterion.
11. As the owner, I want a card request at the Render web service recorded, so that Render fails before more work depends on it.
12. As the owner, I want Render to read the public repository with no access to my GitHub account, so that the host gets the least access.
13. As the owner, I want no secret in this slice, so that a spike endpoint with no guard can leak nothing.
14. As the owner, I want the Worker in front to forward one fixed request only, so that nobody can use it as an open proxy.
15. As the owner, I want every public name free of personal data, so that no URL in the repository points to me.
16. As the owner, I want to start the measurement with one command and leave it, so that ten long waits cost me no time.
17. As the owner, I want a failed check to come to me as a decision brief, so that I decide what a fail means for the stack.
18. As a reviewer, I want to see the wake time with its number of runs, its median and its slowest run, so that I can judge the claim of a free stack.
19. As a reviewer, I want to see the criteria and the date they were set, so that I know they came before the measurement.
20. As a reviewer, I want to read the spike code and the raw results, so that I can check the note against them.
21. As a reviewer, I want the cut file to show M0-3 as done, so that I know how far M0 is.

## 5. Implementation decisions

### The scope (owner, 2026-12-04)

- **Three deployed units.** The slice builds a hello service on Render (path 1), a hello service in a Python Worker (path 2) and a pass-through Worker in front of the Render service.
- **No secret.** No unit holds a key, and no unit calls the Claude API or a database. The API key stays in the owner's password manager. M0-4 is the first slice that calls the API.

### The hello service

- **One contract, two units.** Both hello services answer `GET /hello` with HTTP 200 and a JSON body. The body has these fields:

  | Field | Meaning |
  |---|---|
  | `path` | `render` or `python-worker` |
  | `instance_id` | A random id that the instance makes once, when it starts |
  | `request_count` | The number of hello requests that this instance has answered, this one included |
  | `uptime_s` | The seconds since the instance started |
  | `rss_bytes` | The resident memory of the service process now, or `null` when the runtime cannot report it |
  | `imports` | One entry for each planned library: `ok`, or the name of the error |
  | `python` | The Python version of the runtime |

- **The planned libraries (owner, 2026-12-04).** Path 1 imports FastAPI, the Anthropic SDK and a Postgres driver when the service starts. Each import is guarded, so a failed import gives an entry in `imports` and does not stop the service. No library is called.
- **FastAPI is a spike choice.** The hello service is a FastAPI app on both paths. Cloudflare's page says that a Python Worker supports FastAPI ([FastAPI in Python Workers](https://developers.cloudflare.com/workers/languages/python/packages/fastapi/), read on 2026-12-04). The M1 opening decision on the web framework stays open ([plan.md](../../plan.md) section 11).
- **The Postgres driver is a spike choice, and path 1 only.** Path 1 imports psycopg 3. How a Python Worker reaches a database is a question for the spec of M0-5 ([Hosting candidates](../opening-decisions/hosting-candidates.md)), so the hello service of path 2 imports FastAPI and the Anthropic SDK only.
- **A library that path 2 cannot bundle.** No page confirms the Anthropic SDK on a Python Worker. When the deploy fails because of one library, the note records that library as a fail. The hello service of path 2 then deploys without it, so the other checks can run.
- **Two units with no shared code.** Each hello service has its own dependency list, because the two runtimes take different packages. They share the contract only.
- **Path 1 runs one process.** One server process, with no worker pool, so `rss_bytes` is the memory of the whole service. The Python version of path 1 is pinned in a tracked file, and the note records the version of each path.
- **The instance start on path 2.** Cloudflare takes a snapshot of a Python Worker at deploy time ([how Python Workers work](https://developers.cloudflare.com/workers/languages/python/how-python-workers-work/), read on 2026-12-04). A value that the code makes at import time can therefore be the same in every isolate. So the hello service of path 2 makes `instance_id` and the start time at the first request of an isolate. That the snapshot behaves so is an inference, and the first deploy checks it.

### The pass-through Worker

- **What it does.** It answers `GET /hello` with the status and the body of the Render service's `GET /hello`, unchanged. It adds one response header, `x-upstream-ms`: the milliseconds that it waited for the Render service.
- **What it refuses.** Every other path and every other method gets HTTP 404. The address of the Render service is a fixed setting of the Worker and is not a secret. No part of a request chooses the upstream address.
- **No retry and no wake request.** It makes one upstream request for each request that it gets. It sets no timeout of its own, so the measurement shows what the platform does.
- **A spike choice of language.** It is a JavaScript Worker. The language of the edge guard is not decided here.

### The measurement script

- **Where it runs.** On the owner's laptop, started by the owner with one command, with nobody at the laptop afterwards. It needs no secret. It keeps the laptop awake while it runs.
- **One attempt.** The script waits 20 minutes with no request to either path. It then sends one `GET /hello` to path 1, through the pass-through Worker, and after that one to path 2. Render stops a free web service after 15 minutes with no inbound traffic ([free instances](https://render.com/docs/free)).
- **What it records for each request.** The time of the request, the path, the HTTP status, whether the body is a hello answer, the milliseconds until the first response, the milliseconds until the whole hello answer, `x-upstream-ms`, and the fields `instance_id`, `request_count`, `uptime_s`, `rss_bytes` and `imports`. It records no other response header, no IP address and no host name.
- **A valid cold run on path 1.** A run is valid when the hello answer has `request_count` 1 and an `uptime_s` that is smaller than the seconds the request took. Any other run is recorded as "warm, not valid" and does not count.
- **A first response that is not a hello answer.** Render shows a loading page to a browser while a service starts, and its page does not say what another client gets ([free instances](https://render.com/docs/free), read on 2026-12-04). So when the first response is not a hello answer, the script records it and asks again every 2 seconds, for up to 180 seconds in total. The run then holds both figures: the first response, and the time until the hello answer.
- **How many attempts (owner, 2026-12-04).** The script stops at 10 valid cold runs on path 1, or after 15 attempts.
- **Path 2 on the same schedule.** Every attempt also gives one request to path 2 after the same idle time. The script records whether the request hit a new instance (`request_count` 1). An idle time does not force a new isolate, so a run on path 2 counts whether the instance is new or not.
- **A warm burst at the end.** After the last attempt the script sends 20 requests in a row to each path and records each one. The burst gives the warm time of each path, a warm reading of `rss_bytes` on path 1, and more requests for the error check of path 2.
- **The output.** One line for each request, in a file that the slice tracks as the raw results. The script also prints a summary: for each path the number of runs, the median, the fastest and the slowest time, and pass or fail for each criterion of section 6.

### The deploys (owner, 2026-12-04)

- **Render reads the public Git URL.** The owner creates the web service in the Render dashboard from the public URL of the repository, with the slice's branch. Render's GitHub app is not installed. Such a service deploys a chosen branch and has manual deploys only ([web services](https://render.com/docs/web-services), [deploys](https://render.com/docs/deploys), read on 2026-12-04). The owner clicks each manual deploy.
- **The Render service.** The instance type is Free. The region is Oregon, beside the Neon project. Render lists Oregon among the regions of its services, and its page does not name the regions of a Free service ([regions](https://render.com/docs/regions), read on 2026-12-04), so the first deploy confirms it. The assistant gives the owner the value of each field of the form.
- **The card check of Render.** The owner notes any card request while creating the web service. On a card request the owner enters no card, path 1 stops, and the owner gets a decision brief on the fallbacks.
- **The Workers.** The owner signs in to Cloudflare once, in the owner's own terminal. The implement session then runs each deploy of the two Workers, as the assistant ran the Neon CLI in M0-2. The token of the sign-in sits outside the repository. No agent reads, prints or copies it.
- **The tools.** A Python Worker is deployed with `pywrangler`, which needs `uv` and Node ([Python Workers](https://developers.cloudflare.com/workers/languages/python/), read on 2026-12-04). The tools are installed as development dependencies of the spike, with their lock files tracked.
- **The public names (owner, 2026-12-04).** The workers.dev subdomain of the account is `chromist-warehouse`, if that name is free. The Render service is `chromist-warehouse-spike`. Cloudflare's page does not say how it chooses a default subdomain ([workers.dev](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/), read on 2026-12-04). So the owner checks the subdomain in the dashboard before the first deploy, and sets it if it holds personal data. When a name is taken, the owner chooses another name that holds no personal data.

### Where the code and the results live (owner, 2026-12-04)

- **The spike code.** A top-level `spikes/` folder holds the three units and the script. It stays in the public history. The M1 opening decision on the [repo layout](../opening-decisions/repo-layout.md) decides what happens to the folder.
- **The spike-results note.** A new note in `docs/research/` holds the result of every check of section 6, each with pass or fail, the number of runs, the median, the fastest and the slowest time, the date of the run and the place of the measurement. M0-3 starts the note, and M0-9 completes it for the other spikes.
- **What the note never holds.** An IP address, a host name, a city, the name of a network provider, an account id or an account email. It gives the place of the measurement as the owner's laptop in Australia.

### Documents that ride in this pull request

- The M0 cut: M0-3 becomes "done" in the last commit of the slice.
- The [provider table](../research/provider-accounts.md): the Render row gains the card result at the first free resource and what now exists. The Cloudflare row gains the two Workers.
- The new spike-results note.

## 6. Testing decisions

A good check here calls a deployed unit from outside, as a customer's browser would, and reads only what the unit answers. It does not read how the unit is written.

**The seam.** One seam: `GET /hello` over HTTP, at the public address of each path. The measurement script is the only caller. The same seam serves a local check before the first deploy: the script runs against a hello service on the laptop, with no idle time.

**Checks before the deploy.** These run on the laptop and need no account.

| Case | Expected result |
|---|---|
| The hello service of path 1, started on the laptop | `GET /hello` gives HTTP 200 and every field of the contract |
| A second request to the same instance | The same `instance_id`, and `request_count` 2 |
| The script against the local hello service, with no idle time | Every run is "warm, not valid", and the summary gives no wake time |
| The summary of the script, fed with recorded lines: a cold run inside the limit, a cold run over the limit, a warm run, and a first response that is not a hello answer | Pass, fail, "not valid" and fail, in that order |
| The pass-through Worker, run locally: `GET /hello` | The upstream status and body, and the header `x-upstream-ms` |
| The pass-through Worker, run locally: another path, another method, and a request that names another upstream address | HTTP 404, and no upstream request |

**Time box (owner, 2026-12-05).** Two sessions for the build and the deploys, and one measurement run with nobody at the laptop. A deploy on one path that is not live after 60 minutes of work stops and comes to the owner as a decision brief.

**Pass or fail criteria, path 1.** Render behind the pass-through Worker.

| Check | Pass | Fail |
|---|---|---|
| Card request | No card request while the owner creates the web service | Any card request. The owner enters no card, and path 1 stops |
| The imports | FastAPI, the Anthropic SDK and psycopg each report `ok` | Any other entry |
| The number of runs | 10 valid cold runs inside 15 attempts | Fewer than 10. The check has no result, and the owner gets a decision brief |
| The wake time | In every valid cold run, the whole hello answer arrives within 60 seconds of the request | One run over 60 seconds |
| The Worker can wait | In every valid cold run, the first response is the hello answer with HTTP 200 | A first response that is anything else: an error from Cloudflare, an error from Render or a loading page |
| RAM | In every valid cold run, `rss_bytes` is 256 MB or less (268,435,456 bytes) | One reading over the limit, or no reading |

**Pass or fail criteria, path 2.** The Python Worker.

| Check | Pass | Fail |
|---|---|---|
| Card request | No card request at the first deploy of a Worker | Any card request. The owner enters no card, and path 2 stops |
| The imports | FastAPI and the Anthropic SDK each report `ok` | Any other entry, or a library that the deploy cannot bundle |
| The first request after idle | In every attempt, the whole hello answer arrives within 3 seconds of the request | One request over 3 seconds |
| The CPU limit | No request of the run gets Error 1102, the burst included | One Error 1102 |
| RAM | No request of the run fails on the memory limit of 128 MB | One such failure |

**Figures that are recorded with no pass or fail.**

- The median, the fastest and the slowest time of each path, for the cold runs and for the warm burst.
- `x-upstream-ms` for each run of path 1, so the note shows the share of the Render service in the wait.
- The reading of `rss_bytes` on path 1 after the warm burst.
- The number of attempts on path 2 that hit a new instance. The pass of path 2 does not prove a cold start when that number is zero, and the note says so.
- The memory figure of the Python Worker from the Cloudflare dashboard, if the Free plan shows one. The owner reads it. The baseline of the runtime is not known, so the figure has no limit.

**On a fail.** The measurement stays in the note with its fail. A fail removes no path by itself: the owner gets a decision brief, as the answer on the [hosting candidates](../opening-decisions/hosting-candidates.md) says. The slice closes when every check has a recorded result.

**Reviews.** The review agent reads the diff when the last ticket is done. It checks the note against the raw results. For the documents it checks personal data, links to files outside the repository and the glossary terms.

## 7. Out of scope

- Any call to the Claude API, and the place of the API key in a local file. They start in M0-4.
- Streaming through the Worker, and server-sent events. They belong to M0-4.
- Whether a streamed Claude call fits under the 10 ms CPU limit. M0-4 measures it. This slice records only whether a hello request gets Error 1102.
- Neon, pgvector and the wake time of the database. They belong to M0-5, with the question of how a Python Worker reaches a database.
- Turnstile, quotas, replay mode and every other duty of the edge guard.
- A request that keeps the Render service awake. It is an option for the decision brief after a failed wake check, and for the stack ADR of M0-9.
- The Railway and Vercel fallbacks. They are tested only on a failure.
- Lint, format, tests in CI and the repo layout. They start in M1.
- The choice of the web framework, the Postgres driver and the language of the edge guard for the product. The choices of this spike bind nothing.

## 8. Further notes

- **The limit of 60 seconds can fail on Render's own figure.** Render's page gives about one minute for the start of a free web service. The owner set the limit from the product: a wake request can start when the page opens, and the customer then reads, taps and types before the first message.
- **Render and the 750 hours.** The measurement uses a few hours of the 750 free instance hours of a month. The service sleeps again after each run.
- **A request from somebody else.** Both addresses are public. A request from a crawler during the idle time wakes the Render service. The run is then "warm, not valid", and the script makes another attempt. This is why the script allows 15 attempts for 10 runs.
- **What a pass on RAM does not prove.** The hello service loads the libraries and uses none. Telmi's service will use more memory under load. The limit of 256 MB keeps half of the 512 MB for that.
- **What `rss_bytes` is on path 2.** A Python Worker cannot read its resident memory, so the field is `null` there. The dashboard of Cloudflare has a memory chart ([metrics](https://developers.cloudflare.com/workers/observability/metrics-and-analytics/), read on 2026-12-04). Its page does not say whether the Free plan shows it.
- **The dashboard of Render.** Render's page does not say whether a Free service shows memory in the dashboard. The service reports its own figure, so the check does not depend on the dashboard.
- **The services stay up after the slice.** M0-4 builds on the pass-through Worker and on both hello services. After the merge the owner sets the branch of the Render service to `main`. M0-9 decides when the spike services are deleted.
- **The implement sessions and the worktree.** plan.md section 9.3 gives each slice its own git worktree. No other slice runs now, and the tickets are in the main checkout, so the owner decides at the first `/implement` where the sessions run.
- **Facts from provider pages.** Every fact above with a link was read on 2026-12-04. A fact that the first deploy contradicts is corrected in the spike-results note.

## 9. High-risk mark

No. The slice holds no secret, spends no money, stores no data of a customer and changes no guard file.

One case changes the mark. The tools of path 2 can create folders that `.gitignore` does not list. A ticket that adds an entry to `.gitignore` changes a build guard, so its diff is high-risk and the owner reads it.
