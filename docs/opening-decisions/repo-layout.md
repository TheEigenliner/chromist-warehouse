# Repo layout

Milestone: M1
Status: open. The owner decides it from a decision brief at the start of M1, before the first code that depends on it.

## Question

What are the top-level folders of the repository, and where does shared code live?

[plan.md](../../plan.md) section 5 lists ten parts. Milestone M1 lists "repo layout" as a decision, but the layout shapes every later milestone, so it is decided at the start of M1.

The layout must give a home to: Telmi's service; the edge guard; the Shop front and Behind the Counter; the MCP server; database migrations and seed files; the corpus documents; the eval sets and their results; the sprite parts; ADRs and other documents; and the learning evidence.

Decide:

1. **One repository or several.**
2. **The folders.** A name and a purpose for each top-level folder.
3. **Shared functions.** Where the fit check, the price function and the other tool functions live, so that Telmi's tools, the owner-only form page and the MCP server all call the same code.
4. **Data as files.** Which data lives in the repository as reviewed files (seeds, documents, eval sets) and where.

Depends on [Hosting free tiers and card requirements](../research/hosting-free-tiers.md), the public repository rules in [plan.md](../../plan.md) section 7, and [Front end technology](./front-end-technology.md).

## Notes

Settled in [plan.md](../../plan.md) section 7: the repository root is `chromist-warehouse/` alone, and `docs/` already holds `adr/`, `opening-decisions/` and `research/`. `docs/learning/` is reserved for the rejected-diff log and the bugs-caught log. Settled in plan.md section 9.3: `docs/cuts/` holds each milestone's cut and `docs/specs/` holds each slice's spec. The list of high-risk paths is written when this layout is decided.
