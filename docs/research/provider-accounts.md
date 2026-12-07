# Provider accounts, card requests and free limits

Slice: M0-2 ([spec](../specs/m0-2-guards-and-accounts.md), [M0 cut](../cuts/m0.md)).

This note answers spike question 5 of [plan.md](../../plan.md) section 10: does a provider ask for a card? It also holds the free limits that the M0 spikes measure against.

- **The card results** are the owner's report of 2026-12-04, from the owner's signups. The assistant created the Neon project with the Neon CLI, after the owner's sign-in, and that command met no card request.
- **The limits** were read on 2026-12-04 from each provider's own page. The assistant drafted them. No limit is copied from the older [hosting research](./hosting-free-tiers.md).
- **The owner's check.** The owner checked each row of the table and said so on 2026-12-04.
- **The changes of M0-3.** On 2026-12-07 the Cloudflare row and the Render row gained the card results and the resources of slice M0-3 ([spec](../specs/m0-3-hello-endpoint-and-cold-start.md)). They date from 2026-12-06. The assistant filled the form of the Render web service in the owner's signed-in browser, and it ran each deploy of the two Workers after the owner's sign-in. No step showed a card request, and nobody entered a card. The owner checked the two changed rows and said so on 2026-12-07.

## Summary

- No provider asked for a card. Cloudflare, Neon and Render pass the card check at signup. All three also pass it at the first free resource. For Render that resource is the web service of M0-3, created on 2026-12-06.
- The Claude Console asked for no card at any step, and no card is on file.
- Cloudflare asked for no card at the first deploy of a Worker, on 2026-12-06.
- M0-3 measured against the limits of the Cloudflare row and the Render row. The [spike-results note](./spike-results.md) holds what it saw. Three readings there are higher than a figure of the table and stay open: the CPU figure of the Render service, and the CPU time and the memory usage of a Python Worker. The limits of the table stay as the pages gave them on 2026-12-04.
- The only Claude API key is in a Console workspace with a spend limit of US$5 a month. Auto-reload is off.
- No limit that both notes hold has changed since the older note of 2026-11-20. The section "Differences from the older note" lists what did change.

## The provider table

Every link was read on 2026-12-04.

| Provider | Card request | What exists | Free limits that the M0 spikes depend on |
|---|---|---|---|
| Anthropic (Claude Console) | No, at any step. No card is on file. | The monthly API credit is claimed. One workspace has a spend limit of US$5 a month. Auto-reload is off. One API key exists in total, and its scope is that workspace. The key is in the owner's password manager. | Nothing here is free: the workspace limit is the backstop for real spend.<br>A workspace can have its own spend limit. With none set, the limit of the organization applies ([rate limits](https://platform.claude.com/docs/en/api/rate-limits)).<br>At a workspace limit that the owner set, a request fails with HTTP 400 and the error type `invalid_request_error` ([rate limits](https://platform.claude.com/docs/en/api/rate-limits)).<br>A key with the scope of one workspace reaches only the resources of that workspace ([workspaces](https://platform.claude.com/docs/en/manage-claude/workspaces)).<br>Usage is paid from prepaid credits. With no credits, API calls stop. Auto-reload buys credits when the balance falls below a threshold, so it must stay off ([paying for API usage](https://support.claude.com/en/articles/8977456-how-do-i-pay-for-my-claude-api-usage)). |
| Cloudflare | No, at signup. No, at the first free resource (one Turnstile widget). No, at the first deploy of a Worker and at the deploy of the second Worker (M0-3, 2026-12-06). | The account. A Turnstile widget. Since 2026-12-06, from M0-3: the workers.dev subdomain `chromist-warehouse` and two Workers on the Workers Free plan. `hello-python-worker` is a Python Worker with the hello service of path 2. `pass-through-worker` is a JavaScript Worker in front of the Render service. Neither Worker holds a secret. | Workers Free: 100,000 requests a day, reset at midnight UTC. Over the limit a request gets Error 1027 ([limits](https://developers.cloudflare.com/workers/platform/limits/), [pricing](https://developers.cloudflare.com/workers/platform/pricing/)).<br>10 ms of CPU time for each HTTP request. Time spent waiting on `fetch` does not count ([limits](https://developers.cloudflare.com/workers/platform/limits/)).<br>No hard limit on the duration of a Worker that an HTTP request starts ([limits](https://developers.cloudflare.com/workers/platform/limits/)).<br>128 MB of memory for each isolate. 50 subrequests for each invocation. Six connections can wait for response headers at one time. The global scope must run within 1 second ([limits](https://developers.cloudflare.com/workers/platform/limits/)).<br>A Worker can return a response before the whole body exists. The page does not name server-sent events ([streams](https://developers.cloudflare.com/workers/runtime-apis/streams/)).<br>A Python Worker needs the `python_workers` compatibility flag ([Python Workers](https://developers.cloudflare.com/workers/languages/python/)).<br>Turnstile Free: up to 20 widgets, 10 hostnames for each widget, challenges with no limit ([Turnstile plans](https://developers.cloudflare.com/turnstile/plans/)). |
| Neon | No, at signup. No, at the first free resource (the first project). | The account. One project, in the region `aws-us-west-2`, with Postgres 18. | The Free plan costs US$0 a month, is not a trial and needs no card ([pricing](https://neon.com/pricing)).<br>Storage: 1 GB for each project, 20 GB over all projects ([plans](https://neon.com/docs/introduction/plans)).<br>Compute: 100 CU-hours for each project each month, which is 400 hours at 0.25 CU. Autoscaling goes up to 2 CU. When the hours are used up, the compute is suspended until the next billing period ([plans](https://neon.com/docs/introduction/plans)).<br>Network transfer out: 5 GB for each project each month. 10 branches for each project. 100 projects ([plans](https://neon.com/docs/introduction/plans)).<br>The database scales to zero after 5 minutes with no activity. On the Free plan this setting is fixed. The page gives a wake time of a few hundred milliseconds; no spike has measured it ([scale to zero](https://neon.com/docs/introduction/scale-to-zero)).<br>pgvector is available on every plan, and it is enabled once in each database ([pgvector](https://neon.com/docs/extensions/pgvector)). The listed version for Postgres 18 is 0.8.7 ([extensions](https://neon.com/docs/extensions/pg-extensions)).<br>`max_connections` is 112 at 0.25 CU, and 105 of them are for the application. The pooler accepts up to 10,000 client connections ([connection pooling](https://neon.com/docs/connect/connection-pooling)). |
| Render | No, at signup. No, at the first free resource (the web service of M0-3, 2026-12-06): the form showed no card field, and Render created the service with no card step. | The account. Since 2026-12-06, from M0-3: one Free web service, `chromist-warehouse-spike`, in the region Oregon. It runs the hello service of path 1 from the public Git URL of the repository. Render's GitHub app is not installed. The service holds no secret and no environment variable. | A Free web service spins down after 15 minutes with no inbound traffic. The page gives about one minute for the next start ([free instances](https://render.com/docs/free)).<br>A Free instance has 512 MB of RAM and 0.1 CPU ([free instances](https://render.com/docs/free), [pricing](https://render.com/pricing)).<br>750 Free instance hours for each workspace each calendar month. When they are used up, every Free web service is suspended until the next month ([free instances](https://render.com/docs/free)).<br>Outbound bandwidth: 5 GB a month are included ([pricing](https://render.com/pricing)). Over that amount, with no payment method, every Free service is suspended for the rest of the month ([free instances](https://render.com/docs/free)).<br>Build minutes: 500 a month are included ([pricing](https://render.com/pricing)). Over that amount, with no payment method, new builds are off for the rest of the month ([free instances](https://render.com/docs/free)).<br>A Free web service has no persistent disk, no shell access and one instance only. Render can restart it at any time ([free instances](https://render.com/docs/free)).<br>The first-deploy tutorial says that its free resources need no payment ([first deploy](https://render.com/docs/your-first-deploy)). |

## What the table does not hold

The table holds no account email, no account id, no project id and no credit amount. It does not name the owner's Claude plan. It holds no key and no part of a key.

The table does name the free plans of Cloudflare, Neon and Render, because each limit belongs to one of them.

## The real-secret check

The spec of M0-2 planned one run of the real-secret check for each real secret (section 6 of the [spec](../specs/m0-2-guards-and-accounts.md)). The owner dropped that check on 2026-12-04. One secret has a result. No value was shown to anyone.

| Real secret | Planned result | Result |
|---|---|---|
| The Claude API key | "blocked" | "not blocked" (the owner's two runs of 2026-11-30) |
| The Neon database URL with its password | "blocked" | Not checked |
| The Turnstile secret key | "blocked" | Not checked |
| The Turnstile site key | "not blocked" | Not checked |

The Claude key is "not blocked" because no rule of the scan covers its kind. Section 8 of the spec holds this limit and what limits the damage.

## Differences from the older note

The older [hosting research](./hosting-free-tiers.md) was read on 2026-11-20. Every limit that both notes hold has the same value on 2026-12-04. Four things differ.

1. **The CPU figure of a Render Free instance.** The older note gives Render's pricing page as its source. The reading of 2026-12-04 found the RAM figure in the pricing table and the CPU figure on the page on free instances. The value is the same: 0.1 CPU.
2. **The status of Python Workers.** The older note takes "generally available" from a post on Cloudflare's blog. The documentation page on Python Workers, as read on 2026-12-04, states no status. This note does not repeat the status.
3. **Three limits are new here.** The older note does not hold Neon's limit of 10 branches for each project, the pgvector version for Postgres 18 or Render's 500 build minutes a month.
4. **The card results are now measured.** The older note found no card requirement on paper, and it named Render as a risk. The owner's signups met no card request at Cloudflare, Neon or Render. For Render this covered the signup only, until M0-3 created the web service on 2026-12-06. That step met no card request.

The older note has no Anthropic section. Section 5 of [Claude API facts](./claude-api-facts.md) holds the reading of 2026-11-20 on workspaces and spend limits, and the Anthropic row agrees with it.
