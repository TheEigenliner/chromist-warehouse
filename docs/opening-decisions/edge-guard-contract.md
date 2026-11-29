# Edge guard contract with Telmi's service

Milestone: M3
Status: open. The owner decides it from a decision brief at the start of M3, before the first code that depends on it.

## Question

What is the contract between the edge guard and Telmi's service?

[plan.md](../../plan.md) section 5 puts a small Cloudflare Worker in front of everything: it serves replay mode, checks Turnstile, counts quotas and holds the daily spend switch. Section 7 sets the visit limits. The plan does not say how the two sides talk, and that contract is built in M0, used from M3 and finished in M11.

Decide:

1. **Streaming.** The protocol for a streamed answer from Telmi's service through the edge guard to the browser.
2. **Cold start.** What the edge guard does while Telmi's service wakes: wait, show the tap-to-wake screen, or serve replay mode.
3. **Trust.** How Telmi's service knows a request came through the edge guard, so that a direct call that skips Turnstile fails.
4. **The visit.** Who creates the random browser ID and the visit, who checks them, and how a returning customer resumes a visit.
5. **Counters.** Where the visit count, the per-IP daily limit and the daily spend counter live, and which side owns each.
6. **Spend.** How the cost of each model call reaches the spend counter, and who switches the site to replay mode.
7. **Failure.** What the customer sees when either side fails.

Depends on [Hosting free tiers and card requirements](../research/hosting-free-tiers.md) for Worker timeouts, streaming and storage.

## Facts from the research (2026-11-20)

From [research/hosting-free-tiers.md](../research/hosting-free-tiers.md):

- A Worker on the free plan has 100,000 requests a day and 10 ms of CPU per request; time spent waiting on an upstream `fetch` does not count, and there is no hard duration limit while the client stays connected.
- Body streaming through a Worker is documented. Server-sent events are not named, so M0 must test them.
- KV cannot hold a quota or spend counter: it allows 1,000 writes a day and is not atomic. A Durable Object or D1 can.
- Static assets are free and unlimited only when their requests skip the Worker. Routed through it, they count against the daily allowance.
- There are two cold starts. Render's free service sleeps after 15 minutes and takes about a minute to wake. Neon's free database sleeps after 5 minutes and wakes in a few hundred milliseconds (documented, not measured).
- Render's free service has 512 MB of RAM, 0.1 CPU and 750 hours a month.

## Notes

It can now use the streaming and cold-start measurements of the M0 hosting spike.
