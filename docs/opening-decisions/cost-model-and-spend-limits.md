# Cost model and spend limits

Milestone: M3
Status: open. The owner decides it from a decision brief at the start of M3, before the first code that depends on it.

## Question

What does one visit cost with the confirmed prices, and which limits keep the monthly credit safe?

The research in [Claude API facts](../research/claude-api-facts.md) confirmed the Haiku 5.5 token price in [plan.md](../../plan.md) section 7, and contradicted the figures built on it:

- "1,000 demo conversations cost about US$2.45" is wrong. The recomputed range is US$11 to US$22 with prompt caching, and US$52 to US$97 without. Every token count behind the range is an assumption until M5 measures it.
- The 1.5-cent visit holds only with prompt caching.
- Haiku 5.5 thinks by default. Thinking is billed as output and kept in later context as input. The plan does not cost it.
- A workspace spend limit is monthly, not daily. The plan's "global daily spend counter" must be the project's own.
- Three different limit errors can reach the site (the workspace limit, zero credit, a rate limit). Replay mode must catch each one.
- The Sonnet 5.5 fallback is not a drop-in swap: it rejects forced tool use and costs about 20 times more per token.
- The monthly plan credit is claimed on claude.ai, not in the Console, and it expires each cycle.

The cost model drives the visit limits (section 7), the trace row from M3, the CI budget in M5 and the launch controls in M11, so its shape is decided at the start of M3. The final numbers stay in M5 and M11.

Decide:

1. **Thinking.** Whether Telmi thinks, at which effort, and whether the real-world gate thinks.
2. **Prompt caching.** Whether the design depends on it, and what must stay fixed so that the cache holds.
3. **The budget.** How the monthly credit divides between public visits, CI eval runs and the owner's own work.
4. **The limits.** Which limits exist (per visit, per day, per month), who enforces each, and what happens at each one.
5. **The fallback model.** Whether the "Sonnet for one step" fallback survives, given its limits and its price.
6. **The published figure.** Which cost figure the site publishes, and how it is labelled before M5 measures it.

The findings are in [research/claude-api-facts.md](../research/claude-api-facts.md). The edge guard side of the counters belongs to [Edge guard contract with Telmi's service](./edge-guard-contract.md).

## Notes

It must be decided before M3 makes the first model call. The workspace spend limit of M0 does not wait for it.
