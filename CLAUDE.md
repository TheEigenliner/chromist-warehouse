# Chromist Warehouse

## Guards

- Never commit with `--no-verify`, and never override `core.hooksPath`. The gitleaks hook in `.githooks/` must run on every commit.
- Never add a `.gitattributes`, `.gitleaks.toml` or `.gitleaksignore` file without the owner's approval. Each can hide content from the secret scan.

## Agent skills

### Issue tracker

Tickets are local Markdown files in `.scratch/`, which git ignores. Specs are public files in `docs/specs/`. The build uses no GitHub issues. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, recorded as a `Status:` line in each ticket file. A build ticket ends as `done`; a wayfinding ticket uses `claimed` and `resolved`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `CONTEXT.md` and `docs/adr/` at the repository root. See `docs/agents/domain.md`.
