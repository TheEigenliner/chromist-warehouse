# Hosting candidates

Milestone: M0
Status: decided by the owner on 2026-11-29, from the decision brief below.

## Question

Which candidates does the M0 hosting spike test?

[plan.md](../../plan.md) section 10 proposes Python on a free host, Postgres on Neon and a Cloudflare Worker in front. The [hosting research](../research/hosting-free-tiers.md) found no card requirement and no broken limit in that stack. It also found that Python Workers are generally available since 2026-09-21, which makes the all-Cloudflare option stronger than section 10 assumed.

Three facts are still unmeasured:

1. Whether server-sent events pass through a Worker without buffering.
2. Whether a streamed Claude call fits under the 10 ms CPU limit of the Workers free plan.
3. Whether the Anthropic SDK runs on Python Workers.

## Decision brief

| Option | What M0 tests | Trade-off |
|---|---|---|
| A | Render for Python, a Cloudflare Worker in front, Neon | Least work. It gives no comparison for the stack ADR. |
| B (recommended) | Option A, and an all-Cloudflare Python Worker | One more hello endpoint. It needs the same three accounts. |
| C | All-Cloudflare first, Render only on a failure | It skips the cold-start measurement that only Render has. |

Recommendation: option B. Both paths run on the Cloudflare, Neon and Render accounts, so the second path costs no new signup. The stack ADR of M0-9 then rests on two measured paths.

## Answer

The owner chose option B on 2026-11-29.

- **Path 1, the section 10 stack.** The Python backend runs on a Render free web service. A Cloudflare Worker sits in front. The database is Neon.
- **Path 2, all-Cloudflare.** The Python backend runs as a Python Worker on the Workers free plan.
- **Accounts.** Cloudflare, Neon and Render. Slice M0-2 creates them and records any card request ([M0 cut](../cuts/m0.md)).
- **Fallbacks.** Railway Free and Vercel Hobby stay as fallbacks. A fallback is tested only when both paths fail, or when Render asks for a card.
- **What reopens the stack.** Only a failed spike check. The owner then decides from a new decision brief.

The spikes that measure the two paths are slices M0-3, M0-4 and M0-5. Each spec sets its own time box and pass or fail criteria before the run. How the Python Worker of path 2 reaches a database is a question for the spec of M0-5.
