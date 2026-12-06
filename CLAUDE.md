# Chromist Warehouse

## Guards

- Never commit with `--no-verify`, and never override `core.hooksPath`. The gitleaks `pre-commit` hook in `.githooks/` must run on every commit.
- Never push with `--no-verify`. The gitleaks `pre-push` hook in `.githooks/` must run on every push.
- Never change a file in `.githooks/` without the owner's approval. Every file there is part of the secret scan or of its tests.
- Never change `.claude/settings.json` without the owner's approval. It holds the deny rule for the secret files.
- Never add a `.gitattributes`, `.gitleaks.toml` or `.gitleaksignore` file without the owner's approval. Each can hide content from the secret scan.
- Never read, print or copy a secret file or a secret value. This holds for every tool, and for every shell command. It also holds for an MCP tool that returns a connection string.

`.claude/settings.json` denies the file tools access to the secret files that `.gitignore` lists. `.env.example` stays readable: in the deny list, its entry must stay after the `.env.*` entry.

The same file denies three MCP tools:

- `mcp__neon__get_connection_string`. It is the tool of the Neon MCP server that returns a connection string. The entry depends on the server name `neon`. The owner approved it on 2026-12-04. No session has tested it live.
- `mcp__cloudflare__execute`. It is the tool of the Cloudflare MCP server that runs any call against the Cloudflare API. A call to an endpoint that makes or returns a token gives that token back.
- `mcp__cloudflare__whoami`. It returns the account id of the connection.

The two Cloudflare entries depend on the server name `cloudflare`. The owner approved them on 2026-12-06. On that day the app removed both tools from a running session, right after the change. No session has seen a refused call. The tools `docs` and `search` of the Cloudflare server stay usable.

A test on 2026-11-30 (Claude Code 2.1.303), in a session at the repository root, showed what the deny rule stops:

- The file tools: a read, an edit and a write of a secret file are refused.
- A shell command that names the file: `cat`, `head` and `grep` are refused.

The deny rule is not a boundary for the shell. The Claude Code documentation names two cases that it does not stop:

- A command that reads a file and does not name it, such as `grep -r` over a folder.
- A program that opens the file itself, such as a Python script.

A session that starts in a subfolder is not tested. The rule on secret files covers all three cases.

## Agent skills

### Issue tracker

Tickets are local Markdown files in `.scratch/`, which git ignores. Specs are public files in `docs/specs/`. The build uses no GitHub issues. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels, recorded as a `Status:` line in each ticket file. A build ticket ends as `done`; a wayfinding ticket uses `claimed` and `resolved`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `CONTEXT.md` and `docs/adr/` at the repository root. See `docs/agents/domain.md`.
