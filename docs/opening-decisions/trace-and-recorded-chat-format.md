# Trace and recorded-chat format

Milestone: M3
Status: open. The owner decides it from a decision brief at the start of M3, before the first code that depends on it.

## Question

What one format records a visit, so that it serves traces, Behind the Counter, replay mode and the evals?

[plan.md](../../plan.md) writes a minimal trace row from the first model call in M3, adds full spans in M5, shows them in Behind the Counter, serves recorded conversations as replay mode, publishes recorded sample chats, and deletes each visit within 24 hours. These are five uses of one record, built in different milestones.

Decide:

1. **The structure.** How a visit, a message and a span relate, and which kinds of span exist (model call, tool call, retrieval, real-world gate).
2. **Span fields.** The fields every span carries, including tokens, cost and latency.
3. **Message text.** Whether a span stores the customer's words, given the 24-hour deletion promise, and what may survive deletion without text.
4. **A recording.** What a recorded chat is: a frozen visit, or a separate hand-made file. How one is made, cleaned and approved for public use.
5. **Replay.** What the edge guard needs from a recording to play it back with voice and face states.
6. **Growth.** How the M3 trace row grows into the M5 spans without a rewrite.
7. **A standard.** Whether the names follow OpenTelemetry or the project's own terms.

Depends on [Edge guard contract with Telmi's service](./edge-guard-contract.md) for how a visit is identified, and on [Privacy notice wording and the notices a customer must see](./privacy-notice-wording.md) for what the project may store.

## Notes

It must be decided before M3 writes the first trace row.
