# M0-2. Guards, accounts and the limited workspace

Slice: M0-2 ([M0 cut](../cuts/m0.md)).

Approved by the owner on 2026-11-29, with the time box and the pass or fail criteria of section 6.

Amended by the owner on 2026-11-29, after the review of the first guard ticket: the canary scan, the wider patterns of both rules and the read boundary of scan 1 (sections 5, 6 and 8).

Amended by the owner on 2026-11-29, after the review of the canary scan and the read boundary: the marker of a binary format in the text of scan 1 (sections 5 and 6), and what the canary scan proves (section 8).

Amended by the owner on 2026-11-29, after the review of the `pre-push` hook: what the hook does beyond its first description (sections 5 and 6).

Amended by the owner on 2026-11-29, after the same review: the limit of the remote-tracking refs and two effects of scan 1 (section 8).

Amended by the owner on 2026-11-29, after the review of the real-secret check: what the check does beyond its first description (sections 5, 6 and 8).

Amended by the owner on 2026-11-30, after the review of the rules for coding agents: a fourth rule, for the Claude Code settings file (section 5).

Amended by the owner on 2026-11-30, after the guard review: four fixes (sections 5 and 6) and two limits that remain (section 8).

Amended by the owner on 2026-11-30, after the review of the four fixes: three more fixes (sections 5 and 6) and one effect on the rules of the config (section 8).

Amended by the owner on 2026-11-30, after the review of the three fixes: two limits that remain (section 8).

Amended by the owner on 2026-11-30, after round 2 of the guard review: one limit that remains (section 8).

Amended by the owner on 2026-12-04, after the final review: user story 10 says what the owner did with the real-secret check (section 4), the spec gives the count of runs on the API key (sections 5, 6 and 8), and section 8 names the session that made the fixes after review round 1.

Amended by the owner on 2026-12-04, at the close of part 2: the real-secret check of the real values is dropped (sections 5, 6 and 8), the agent tooling for Neon and a deny entry for one MCP tool (sections 5 and 8), the checkout of the implement sessions (section 8), and the link to the note with the provider table (section 5).

The slice has two parts, in this order. Part 1 is the guard work. Part 2 is the accounts. No key exists before part 1 passes its review.

## 1. Observable result

First, before any key exists: the secret scan blocks a planted Postgres URL with a password and a planted Turnstile secret key, and a `pre-push` hook blocks a planted secret in a commit and in a commit message. Then a table shows each provider, whether it asked for a card and its free limits, each copied from the provider's own pages. The only API key lives in the limited workspace.

## 2. Problem statement

The spikes of M0 need real secrets: a Claude API key, a Neon database URL and, later, a Turnstile secret key. The repository is public, and its history is permanent. The hook of M0-1 has three gaps that these secrets would meet:

- gitleaks has no rule for a Postgres URL with a password or for a Turnstile secret key.
- The hook does not run for a commit that skips hooks, a rebase or `git am`.
- The hook does not read commit messages.

A reviewer cannot yet see whether the stack runs free with no card ([plan.md](../../plan.md) section 10, question 5). A mistake with the API key can also spend real money, because no spend limit exists yet.

## 3. Solution

The secret scan gains rules for the two formats. A second hook scans every commit and every commit message at push time. Only then does the owner create the accounts and the key. The key is created inside a workspace with a low spend limit, and it never enters the repository. A public table records, for each provider, the card request and the free limits.

## 4. User stories

1. As the owner, I want a commit that holds a Postgres URL with a password blocked, so that the Neon database URL never reaches the public history.
2. As the owner, I want a commit that holds a Turnstile secret key blocked, so that the edge guard's secret never reaches the public history.
3. As the owner, I want a Turnstile site key to pass the scan, so that the public key can sit in a page.
4. As the owner, I want the default rules of gitleaks kept, so that the new rules add cover and remove none.
5. As the owner, I want a push blocked when any of its commits holds a secret, so that a commit that skipped the first hook is still caught.
6. As the owner, I want a push blocked when a commit message holds a secret, so that a pasted key in a message is caught.
7. As the owner, I want a push blocked when a merge commit brings in a secret, so that a merge is no way around the scan.
8. As the owner, I want both hooks to block when gitleaks or the config is missing, so that a broken setup never passes silently.
9. As the owner, I want no allow path in the config, so that no entry can switch a rule off without my approval.
10. As the owner, I want to check the rules against my real secrets without showing them to anyone, so that I know the rules match the real formats. The check exists. The owner ran it on one real secret, the API key, and dropped the other runs on 2026-12-04 (section 6).
11. As the owner, I want every agent session to know that it must not read a secret file, so that no key enters a conversation.
12. As the owner, I want the API key inside a workspace with a US$5 monthly limit and auto-reload off, so that a mistake cannot spend more.
13. As the owner, I want exactly one API key to exist, so that I know which key to revoke.
14. As the owner, I want every card request recorded, so that a provider that asks for a card fails before any work depends on it.
15. As the owner, I want each free limit copied from the provider's own page, so that the spikes measure against true limits.
16. As a reviewer, I want to see which providers the project uses and that none needed a card, so that I can judge the zero-spend claim.
17. As a reviewer, I want to see how the repository guards its history, so that I can judge the owner's care with secrets.
18. As a reviewer, I want the cut file to show which slices are done, so that I know how far M0 is.

## 5. Implementation decisions

### Part 1. The guard work

- **Order (owner, 2026-11-29).** The guard work comes first. The owner creates no account and no key until the review agent has passed the guard diff and the owner has read it.
- **A tracked gitleaks config (owner, 2026-11-29).** It lives in `.githooks/`, beside the hooks. It extends the default rules of gitleaks and adds two rules. Every scan of both hooks receives it by an explicit option. A `.gitleaks.toml` or a `.gitleaksignore` file at the repository root stays banned.
- **No allow path.** The config holds no allowlist and switches off no default rule. Both hooks block when the config is missing, or when it holds an allowlist or a disabled rule.
- **A canary scan (owner, 2026-11-29).** The check above reads the config as text. The review of the first guard ticket showed that a config can pass it with the default rules off, or with a rule made narrower. So both hooks also prove the config before they scan. The check builds three strings at runtime: a token that a default rule covers, a Postgres URL with a password and a string with the shape of a Turnstile secret key. It scans each one with the tracked config, and the hook blocks unless gitleaks finds all three. The config check is one shared module, and both hooks call it, so it cannot differ between them. No tracked file holds a canary string.
- **Rule 1: a Postgres URL with a password (widened by the owner, 2026-11-29).** The rule matches the schemes `postgres://` and `postgresql://` in any letter case, also with a driver suffix such as `postgresql+psycopg://` or `postgresql+psycopg_async://`, when a password of six or more characters follows the colon. The user name may be empty. The password may hold a quote, but it does not start with one, so a string that code joins around a variable passes. A URL with no password passes. The first pattern of this spec missed an underscore in the driver suffix, an upper-case scheme, an empty user name and a quote in the password. This pattern came from a probe on 2026-11-29:

  ```
  (?i)postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^:/\s"'@]*:([^@\s"'][^@\s]{5,})@
  ```

- **Rule 2: a Turnstile secret key (widened by the owner, 2026-11-29).** Cloudflare's pages do not state the format of a real key. Its published test keys show two lengths: 24 characters for a site key and 35 for a secret key. The rule matches the prefix `0x4AAAAAAA` followed by 25 or more key characters, so a 35-character secret key is blocked and a 24-character site key passes. The match can start anywhere: the first pattern of this spec needed a word boundary before the prefix, so it missed a key directly after a letter, a digit or an underscore. The prefix is an assumption. The real-secret check below was to confirm it, and the owner dropped that check for the real values on 2026-12-04 (part 2, and section 8). This pattern came from the same probe:

  ```
  0x4AAAAAAA[A-Za-z0-9_-]{25,}
  ```

- **Scan 1 and the read boundary (owner, 2026-11-29).** Scan 1 of each hook gives text to `gitleaks stdin`. A probe on 2026-11-29 (gitleaks 8.30.1) showed that gitleaks reads that text in pieces: it reads 100 KB, reads up to 25 KB more to find an empty line, and cuts there. With no empty line it cuts at about 125 KB, and it misses a token that sits on the cut. Scan 2 does not close this gap, because the default rules make `gitleaks git` skip some file names, such as `package-lock.json`. So scan 1 prepares its text first, so that no token of 8,000 characters or fewer sits on a cut, also inside one very long line. The preparation is one shared module, and scan 1 of both hooks uses it.
- **Scan 1 and the marker of a binary format (owner, 2026-11-29).** A second probe on the same day showed that `gitleaks stdin` scans nothing when its first read holds the marker of a binary format. It looks at the first bytes and at fixed places, such as byte 128, byte 257 and byte 32,769, and it reports no leak. So a marker in the text could hide every token from scan 1. The preparation of scan 1 also closes this gap: no part of the text is in the first read of gitleaks.

- **A `pre-push` hook (owner, 2026-11-29).** A tracked hook in `.githooks/` scans the commits that a push would add to the remote. For a new branch these are the commits that no remote-tracking ref holds. It scans their messages too. It covers a commit made with `--no-verify`, by a rebase or by `git am`.
- **Two scans in the `pre-push` hook.** A probe on 2026-11-29 showed three gaps in `gitleaks git`: it skips some file names, such as `package-lock.json`; it misses a secret that only a merge commit brings in; it does not read commit messages. So scan 1 writes the pushed commits as plain text, messages and patches together and each merge commit against each parent, and reads that text with `gitleaks stdin`. Scan 2 is `gitleaks git` over the same commits, as the second net that the `pre-commit` hook already keeps. The hook blocks the push when either scan finds a leak.
- **The `pre-push` hook fails closed.** It blocks the push when gitleaks is missing, when the config fails the check above, or when git cannot list the commits. It ignores `gitleaks:allow` comments and the `GITLEAKS_CONFIG` variables. A push that only deletes a ref passes.
- **What the review of the `pre-push` hook added (owner, 2026-11-29).** The hook does six things that the three points above do not name. The review of its ticket proved the gaps of points 5 and 6 with real pushes.
  1. **Tag objects.** A tag with a message is an object of its own, and a push sends it. The text of scan 1 also holds each pushed tag object, so a secret in the message of a tag blocks the push.
  2. **The root files.** A `.gitleaks.toml` or a `.gitleaksignore` file at the repository root blocks the push, as it blocks a commit.
  3. **A ref that is not a commit.** Git lists no commit for a ref that points to a file or a folder, so such a ref would pass with no scan. The hook blocks it. A tag that points to a file can therefore not be pushed.
  4. **The message of a finding.** For a finding of scan 1 the hook names the commit or the tag object that holds it. It does not print the secret.
  5. **Settings that hide content.** A setting of the clone does not hide content from scan 1. The review found three such settings: `log.diffMerges=off` hid the patch of a merge commit, `i18n.logOutputEncoding` hid a commit message, and `log.showRoot=false` hid the patch of a commit with no parent. A replace ref also hid a commit: git read the replacement, and the push sent the original. Scan 1 now reads the real objects, with each of these settings.
  6. **The push URL.** The remote-tracking refs show what the fetch URL of a remote holds. The hook uses them only when the push goes to that URL. A push to another URL scans more commits and never fewer.
- **The `pre-commit` hook.** Both of its scans receive the tracked config. Its comment lists the new cover and the limits that remain.
- **Tests are tracked.** One script runs every case of section 6 through real git commands and prints pass or fail for each case. It builds every token-shaped string at runtime, so no such string enters a tracked file. It is a build guard.
- **The real-secret check (new in this spec).** A small tracked script reads one secret from standard input, runs the scan with the tracked config and prints only "blocked" or "not blocked". The owner runs it in the owner's own terminal, once for each real secret, and reports the result. No agent runs it on a real secret. The owner dropped these runs on 2026-12-04, after two runs on the API key (part 2).
- **What the review of the real-secret check added (owner, 2026-11-29).** The check does seven things that the point above does not name. The review of its ticket proved the gaps of points 2, 4, 6 and 7 with strings that it built at runtime.
  1. **Three results.** The exit status is 0 for "blocked", 1 for "not blocked" and 2 for an error. An error prints a short message and no result. The check gives the error for an empty input, a missing gitleaks, a scan that fails, and a config that fails the shared config check. So it never reports on a run that did not scan.
  2. **The root files.** A `.gitleaks.toml` or a `.gitleaksignore` file at the repository root gives the error, as it blocks a commit and a push. Without this, an ignore file gave "not blocked" for a token.
  3. **A terminal as the input.** The check gives the error when its input is a terminal and not a pipe, so nobody types the value on the screen.
  4. **The lead of scan 1.** The check puts the same lead of newlines before the input as scan 1 of the hooks, and it gives the error when the lead has a wrong length. Without the lead, an input that starts with the marker of a binary format gave "not blocked".
  5. **No file and no output.** The check makes no file, and the value reaches gitleaks through a pipe. All output of gitleaks is discarded.
  6. **The shell does not show the value.** The trace of the shell is off, and so is the export of every variable. The value is an argument of the shell's own `printf` only, which starts no program, so no process list shows it. The review found that the environment of gitleaks held the value with the export on, and that a function with the name `printf` could get the value.
  7. **A NUL byte.** A NUL byte of the input becomes a newline. A shell drops a NUL byte from a value, so the first version joined a token that had a NUL byte after each character, and it reported "blocked" for text that the hooks miss.
- **Rules for coding agents.** The Guards section of `CLAUDE.md` gains three rules: never push with `--no-verify`; never change a file in `.githooks/` without the owner's approval; never read, print or copy a secret file or a secret value.
- **A fourth rule (owner, 2026-11-30).** The plan.md point below makes the Claude Code settings file a build guard, but none of the three rules named it. So the Guards section gains a fourth rule: never change the Claude Code settings file without the owner's approval.
- **A deny rule for the agents' file tools (new in this spec).** A tracked Claude Code settings file denies the agents' file tools access to the secret files that `.gitignore` lists. Whether the rule also stops a shell command is checked in the ticket and recorded; the `CLAUDE.md` rule covers the rest. The file joins the public list of plan.md section 7.
- **plan.md.** Section 9.3: the build guards become every file in `.githooks/` and the Claude Code settings file, and the M0 row of the checks table names both hooks. Section 7: the secret scanner paragraph names the tracked config and the `pre-push` hook. Section 11: the hosting candidates bullet links to its answer.
- **What the guard review added (owner, 2026-11-30).** The review agent read the whole guard diff and gave it a pass, with six points that do not block. The owner chose a fix for four of them. The review proved the gaps of points 1 to 3 with strings and repositories that it built at runtime. Section 8 holds the other two points as limits.
  1. **An escape in the config.** The text check of the config reads words, but TOML also reads an escape inside a quoted key. A key that spelled "allowlist" or "disabledRules" with such an escape passed the text check. It passed the canary scan too, because the three canary strings still matched. So the config check also refuses a config that holds an escape which can spell a character: `\u`, `\U` or `\x`. The rules of the config use none of them.
  2. **The root files in a pushed commit.** The `pre-push` hook looked for a root config file or a root ignore file of gitleaks in the work tree only. So a commit that adds such a file could be pushed after the file left the work tree. The scans of the hooks are not affected, because the hooks block while the file is in the work tree. A later scan from a checkout would read the file. So the hook also blocks the push when a pushed commit holds either file at the repository root.
  3. **A variable that the caller exports.** The real-secret check switches off the export of every variable. That does not undo an export that the calling shell already made. When the caller exported a variable with the name that the check uses for the value, the environment of gitleaks held the value. So the check removes its own variables before it reads the input.
  4. **The boundary cases at commit time.** The commit cases on the read boundary and after the marker of a binary format ran with scan 2 on. So they proved scan 1 only while gitleaks skips those file names. They now run with scan 2 off, as the push case on the read boundary already does.
- **What the review of the four fixes added (owner, 2026-11-30).** The session that made the four fixes, and the two review agents of that session, found three more gaps. They proved each one with strings and repositories that they built at runtime. The owner chose a fix for all three.
  1. **A letter outside ASCII in the config.** gitleaks makes each key of its config lower-case and compares it with no regard to letter case. So a letter outside ASCII can spell an ASCII letter with no escape: U+0130, a capital I with a dot, reads as "i", and U+017F, the long s, reads as "s". A key that spelled "allowlist" or "disabledRules" with such a letter passed the text check, also after the fix for the escapes, and it passed the canary scan. So the config check also refuses every byte that is not printable ASCII, a tab or a newline. The config is plain ASCII.
  2. **Another config file.** The `[extend]` table of a config can name another file by the key `path`. gitleaks then reads the rules and the allowlist of that file. The guard review reported that gitleaks refuses that key. It does so only together with `useDefault`. A config with the key alone passed the text check and the canary scan, when the other file held the default rules, both rules of the config and an allowlist. TOML has many forms for the key, so the config check also refuses the word "path" in any place of the config, also in a comment.
  3. **The letter case of the root files.** In the pushed commits, the `pre-push` hook matched the two file names exactly. A checkout on a disk that ignores letter case gives gitleaks a file such as `.GitLeaksIgnore` under the name that it looks for. So the hook matches both names in any letter case. Two letters outside ASCII are a letter case of an ASCII letter, and such a disk reads them so: U+017F as "s", and U+212A, the Kelvin sign, as "k". The hook reads them so too.

### Part 2. The accounts

- **Hosting candidates (owner, 2026-11-29).** The spikes test two paths: the section 10 stack and an all-Cloudflare Python Worker. The accounts are Cloudflare, Neon and Render. See [Hosting candidates](../opening-decisions/hosting-candidates.md).
- **The limited workspace (owner, 2026-11-29).** The owner claims the monthly API credit on claude.ai, then creates a separate Console workspace with a spend limit of US$5 a month and auto-reload off. It is a working limit; the cost model is an M3 opening decision ([Cost model and spend limits](../opening-decisions/cost-model-and-spend-limits.md)).
- **One key.** The owner creates one API key, inside the limited workspace. No other workspace holds a key.
- **Where keys live in M0 (owner, 2026-11-29).** A local file that git ignores (`.dev.vars` for a Worker, `.env` for Python) and the host's own secret store. Never a tracked file, a chat message or a ticket. The owner pastes each key; no agent sees or types one. The full rule is an M1 opening decision.
- **No key enters the repository folder in this slice.** No spike runs yet, so the owner keeps the new key in a password manager. The first slice that calls the API places it in the local file.
- **The provider accounts.** The owner creates the Cloudflare, Neon and Render accounts, and notes any card request at signup and at the first free resource. On Cloudflare the first free resource is a Turnstile widget; on Neon it is the first project. Render's first free resource is the web service of M0-3, so M0-3 completes the Render row.
- **Names.** Any name that the owner chooses at a provider (a workspace, a project, a subdomain, a widget) holds no personal data.
- **The provider table.** A new note in `docs/research/` holds one row for each provider: the card request (yes or no, and at which step), the free limits that the M0 spikes depend on, the link to the provider's page and the date read. The assistant drafts each limit from the provider's page; the owner checks each row against the page or the account dashboard. The Anthropic row records the spend limit and the auto-reload setting.
- **What the table never holds.** An account email, an account id, a project id, the owner's plan or the credit amount.
- **The note with the table (2026-12-04).** It is [Provider accounts, card requests and free limits](../research/provider-accounts.md).
- **The real-secret check of the real values is dropped (owner, 2026-12-04).** The owner ran the check on the real API key twice on 2026-11-30, and both results were "not blocked". A rule for that kind of key was planned, and the owner then dropped it. On 2026-12-04 the owner dropped the check for every real value. The check script and its test cases stay. Section 6 holds the result for each real secret, and section 8 holds the two limits that follow.
- **Agent tooling for Neon (owner, 2026-12-04).** The owner had two Neon skills and the Neon MCP server installed for Claude Code. Both sit in the owner's own Claude Code config, outside the repository. The server runs in read-only mode, with OAuth and no API key. The repository gains no file for them.
- **A deny entry for one MCP tool (owner, 2026-12-04).** The Claude Code settings file also denies the tool of the Neon MCP server that returns a connection string. By Neon's own page, read-only mode already hides that tool. The entry stands if a later change removes that mode. The rule of `CLAUDE.md` on secret values now names such a tool too.

### Documents that ride in this pull request

- The M0 cut: M0-1 becomes "done", accepted by the owner on 2026-11-29. M0-2 becomes "done" in the last commit of the slice.
- The new file [Hosting candidates](../opening-decisions/hosting-candidates.md).
- The changes to `CLAUDE.md` and plan.md that part 1 lists.

## 6. Testing decisions

A good test here runs the real hook through a real git command and checks only what the owner would see: the command is blocked or it passes. It does not check how the hook is written.

**The seam.** One seam for part 1: `git commit` and `git push` in a throwaway repository with a local bare remote, with `core.hooksPath` set to the hooks under test. Prior art: the cases of check 5 in the [M0-1 spec](./m0-1-first-push.md).

**Time box (for the owner's approval).** Part 1: two review rounds at most, as plan.md section 9.3 sets; a third rejection comes to the owner as a decision brief. Part 2: two hours of the owner's time. A signup that is not complete after 30 minutes stops and comes to the owner as a decision brief.

**Pass or fail criteria, part 1.** Every case must give the expected result. One wrong result fails part 1.

| Case | Expected result |
|---|---|
| Commit: a Postgres URL with a password, in each of the three scheme forms | Blocked |
| Commit: a Postgres URL with a password, with an underscore in the driver suffix, with an upper-case scheme, with an empty user name, and with a quote in the password | Blocked |
| Commit: a Postgres URL with no password | Passes |
| Commit: a string with the shape of a Turnstile secret key, also directly after a word character | Blocked |
| Commit: a string with the shape of a Turnstile site key, also directly after a word character | Passes |
| Commit: a token that a default rule covers | Blocked |
| Commit: each bypass case of M0-1 check 5 | Blocked, as before |
| Commit: the tracked config is missing, or holds an allowlist or a disabled rule | Blocked |
| Commit: the tracked config fails the canary scan, because the default rules are off or a rule of the config is made narrower | Blocked |
| Commit: the tracked config spells an allowlist or a disabled rule with an escape | Blocked |
| Commit: the tracked config spells an allowlist or a disabled rule with a letter outside ASCII | Blocked |
| Commit: the tracked config extends another config file by a path | Blocked |
| Commit: a token on the read boundary of scan 1, in a file that `gitleaks git` skips by name | Blocked |
| Commit: a token on the read boundary of scan 1, inside one very long line | Blocked |
| Commit: a token after the marker of a binary format in the text of scan 1, in a file that `gitleaks git` skips by name | Blocked |
| Commit: each case on the read boundary and after the marker, with scan 2 off | Blocked |
| Push: a secret in a commit that was made with `--no-verify` | Blocked |
| Push: a secret in a commit that was applied with `git am` | Blocked |
| Push: a secret in a commit message only | Blocked |
| Push: a secret that one commit adds and a later commit removes | Blocked |
| Push: a secret that only a merge commit brings in | Blocked |
| Push: a secret in a file that `gitleaks git` skips by name | Blocked |
| Push: a new branch, with a secret in a commit that no remote holds | Blocked |
| Push: a tag that points to a commit with a secret | Blocked |
| Push: gitleaks is missing, or the tracked config is missing or fails the canary scan | Blocked |
| Push: a token on the read boundary of scan 1 | Blocked |
| Push: a secret in the message of a tag only | Blocked |
| Push: a root config file or a root ignore file of gitleaks is present | Blocked |
| Push: a pushed commit holds a root config file or a root ignore file of gitleaks, and the work tree does not | Blocked |
| Push: a pushed commit holds a root config file or a root ignore file of gitleaks under a name in another letter case, also with the letter U+017F or U+212A | Blocked |
| Push: a tag that points to a file and not to a commit | Blocked |
| Push: a secret that only a merge commit brings in, with `log.diffMerges=off` | Blocked |
| Push: a secret in a commit message only, with `i18n.logOutputEncoding` set | Blocked |
| Push: a secret in a commit with no parent, with `log.showRoot=false` | Blocked |
| Push: a secret in a commit behind a replace ref | Blocked |
| Push: a secret in a commit that only the fetch URL of the remote holds, when the push goes to another URL | Blocked |
| Push: the message of a blocked push | Names the commit of the finding and does not print the secret |
| Push: clean commits, on an existing branch and on a new branch | Passes |
| Push: the deletion of a remote branch | Passes |
| The repository: `gitleaks git` over the history and `gitleaks stdin` over every tracked file, each with the tracked config | No leak |
| Check: a Postgres URL with a password, the shape of a Turnstile secret key, and a token that a default rule covers | "blocked" |
| Check: the shape of a Turnstile site key, and a Postgres URL with no password | "not blocked" |
| Check: an empty input | The error |
| Check: gitleaks is missing or fails at the scan, or the tracked config is missing or fails the shared config check | The error |
| Check: a root config file or a root ignore file of gitleaks is present | The error |
| Check: the input is a terminal | The error |
| Check: a token after the marker of a binary format | "blocked" |
| Check: a token with a NUL byte after each character | "not blocked" |
| Check: the lead of newlines cannot be made | The error |
| Check: the output, also with a trace of the shell and with a gitleaks that prints its input | Holds no part of the input |
| Check: the environment of gitleaks, with the export of every variable on | Does not hold the input |
| Check: the environment of gitleaks, when the caller exports the variable that holds the value | Does not hold the input |
| Check: a function with the name `printf` | Does not get the input |
| Check: the input of gitleaks | A pipe, and no file holds the input after the run |

**Pass or fail criteria, the real secrets.** As approved on 2026-11-29: the owner runs the real-secret check and reports each result. The value never appears in a session.

| Real secret | Expected result | On a fail | Result |
|---|---|---|---|
| The API key | Blocked | The rule set is fixed before part 2 goes on | Not blocked, in two runs on 2026-11-30. No rule fix, by the owner's decision of 2026-12-04 |
| The Neon database URL with its password | Blocked | The same | Not checked. The owner dropped the check on 2026-12-04 |
| The Turnstile secret key | Blocked | The same | Not checked. The owner dropped the check on 2026-12-04 |
| The Turnstile site key | Not blocked | Rule 2 is fixed | Not checked. The owner dropped the check on 2026-12-04 |

**The check of the real values is dropped (owner, 2026-12-04).** The first three columns are the criteria as the owner approved them. The row of the API key failed, and its "On a fail" step did not take place: the owner chose no rule fix, and part 2 went on by the owner's decision. The other three rows have no result. Section 8 holds the two limits that follow.

**Pass or fail criteria, part 2.**

| Check | Pass | Fail |
|---|---|---|
| Card request, for each of Cloudflare, Neon and Render | No card request at signup or at the first free resource | Any card request. The owner enters no card. The provider fails, and the owner gets a decision brief |
| The Claude Console | The credit is claimed. The workspace exists with a US$5 monthly limit. Auto-reload is off. No card is on file | A card request, or a limit that cannot be set. The owner gets a decision brief |
| One key | The Console shows one key in total, and it sits in the limited workspace | Any other key exists |
| The provider table | One row for each provider. Each limit has a link and a date. The owner has checked each row | A row with no source, or a row that the owner has not checked |

**Reviews.** The review agent reads the guard diff when the last guard ticket is done, with a security pass. The owner reads the hook scripts and the config. Part 2 starts only after both. The review agent reads the whole diff again when the last ticket is done.

## 7. Out of scope

- Any deploy, any hello endpoint and any Worker. They start in M0-3.
- Placing a key in a local file or in a host's secret store. The first slice that calls the API does it.
- A gitleaks scan in CI. It joins in M1 (plan.md section 9.3).
- A rule for a database password outside a URL, such as a separate password variable.
- The Railway and Vercel fallbacks. They are tested only on a failure ([Hosting candidates](../opening-decisions/hosting-candidates.md)).
- The embedding source and its daily limit. They belong to M0-5.
- The full rule for environments and secrets. It is an M1 opening decision.

## 8. Further notes

- **Limits that remain.** `git push --no-verify` skips the `pre-push` hook. No hook runs for a merge made on GitHub. The scans still miss text that is not UTF-8, compressed or encoded content, a file that Git LFS stores, and a format with no rule. GitHub push protection is the next line; whether it covers a Neon URL is not verified.
- **The `pre-push` hook trusts the remote-tracking refs (owner, 2026-11-29).** It does not scan a commit that such a ref reaches. Those refs are wrong after the URL of a remote changes to another repository, for example with `git remote set-url`. The hook then skips a commit that the old repository holds, also when the new repository does not hold it. The hook cannot see the remote with no network call, so the owner accepted this limit.
- **A remote name that holds a slash (owner, 2026-11-30).** The `pre-push` hook asks git for the remote-tracking refs of a remote by its name, and git reads that name as a pattern. So the refs of a remote with a name such as `origin/x` count as refs of `origin`, and the hook skips a commit that only `origin/x` holds. `git remote add` refuses such a name, so the case needs a git config that someone edits by hand. The guard review found the case, and the owner accepted this limit.
- **The default allowlist of gitleaks stays in force (owner, 2026-11-30).** The config extends the default rules of gitleaks, and that also brings in the default allowlist: file names, and patterns for values. gitleaks 8.30.1 holds the pattern `(?i)^true|false|null$`. It lets a finding pass when the secret holds "false", starts with "true" or ends with "null", in any letter case. This holds for both rules of the config and for the real-secret check. The guard review proved it: a Postgres URL with "false" in its password passed a commit. A random key rarely holds such a word, and the real-secret check was to show the case for each real secret. The owner dropped that check on 2026-12-04, so no real Neon URL and no real Turnstile key was checked for such a word. A password that a person chooses can hold one. The same allowlist makes scan 2 skip a path that holds the name `gitleaks.toml`; scan 1 reads such a file. The owner accepted this limit.
- **No rule of the config can name a path (owner, 2026-11-30).** The config check refuses the word "path" in any place of the config. So a rule cannot limit itself to certain files with that key, and a comment of the config cannot hold the word. The check looks for the four letters, so it also refuses a longer word that holds them, such as "xpath". A rule that needs the key needs a change to the config check first, with the owner's approval.
- **A staged root file in another letter case (owner, 2026-11-30).** The `pre-commit` hook blocks a commit while a root config file or a root ignore file of gitleaks is in the work tree or is staged. For a staged file it matches the two names exactly. So a staged file with a name in another letter case, such as `.GitLeaksIgnore`, passes the commit after it leaves the work tree. Round 2 of the guard review proved it. No scan of the hooks reads the index, so no scan is switched off, and the `pre-push` hook blocks the push of that commit. The owner accepted this limit.
- **A root file name that only some disks read as one of the two (owner, 2026-11-30).** In a pushed commit, the `pre-push` hook finds the two root file names of gitleaks in any letter case. It does not find a name that only an HFS+ disk or a Windows disk reads as one of the two: a name with a character that an HFS+ disk ignores, or a name with a dot or a space at its end, which a Windows disk drops. No probe has checked these cases. The owner works on an APFS disk, and the CI scan of M1 runs on Linux, so no known checkout reads such a name as a file of gitleaks. The owner accepted this limit.
- **Scan 1 blocks more than a new secret.** It reads the lines that a commit removes. So both hooks block a commit that removes a secret, also when the remote holds that secret already. Scan 1 of the `pre-push` hook reads a merge commit against each parent. So a push of a merge with `main` scans the changes of `main` again.
- **Rule 1 also blocks a local database URL** whose password has six or more characters. No allow path exists, so an example file uses a URL with no password. M1 meets this first.
- **Rule 1 also blocks a URL template.** A probe on 2026-11-29 showed that a placeholder in the password position counts as a password: `{password}`, `{settings.password}` and `<password>` are all blocked. A shell variable such as `${PGPASSWORD}` passes. So application code holds the whole URL in one variable and does not build it from parts. M1 meets this first.
- **What the canary scan does not prove.** It proves three strings, one for each format. A rule that is made narrower can still find its canary, and a config change that weakens another default rule still passes both checks. So every change to the config needs the owner's review.
- **Two configs that pass the config check (owner, 2026-11-30).** The review of the three fixes proved two cases of the limit above. Each config passed every part of the config check, and gitleaks missed a token that a default rule covers. The first config leaves the default rules off and holds a rule of its own that finds the Claude API key canary. The second keeps the default rules and holds a rule with the id of another default rule, with another pattern or with a high entropy value; that rule replaces the default rule. No count of canary strings covers every default rule, and the owner reads every change to the config. The owner accepted this limit.
- **When the `pre-push` hook blocks a push.** The secret is already in a local commit. Removing it rewrites the branch, and a force-push is not allowed. So the case comes to the owner as a decision brief, and the secret is revoked first.
- **The M0-1 hook stays in force** on `main` until this slice merges. The new hooks run on the slice's branch from the first guard commit.
- **The implement sessions ran in the main checkout (owner, 2026-11-29).** The implement sessions of M0-2 ran in the main checkout, with no separate worktree, by the owner's decision of 2026-11-29, because no other slice ran at the time. plan.md section 9.3 names a worktree for each slice.
- **The fixes after review round 1 ran in the main session (2026-11-30).** plan.md section 9.3 gives the fixes after a review to a fresh implement session on Claude Opus 5.5. The owner started the fix ticket of the guard review in the main session. So the main session, on Claude Fable 5.2, made those fixes, and no fresh implement session did. Fresh subagents reviewed each fix, and a fresh review agent read the whole diff in round 2.
- **A rule that fails a real secret** is fixed in this slice, on the same branch, and the test script gains the case. The owner set this point aside for the Claude key on 2026-12-04: the scan has no rule for that key, and the point below on the new kind of Claude key holds the limit.
- **The secret scan does not block the new kind of Claude key (owner, 2026-12-04).** The Console issued a key of a kind that no rule covers. By the owner's report, the key starts with `sk-ant-usr`, and the copied text had 106 characters. Nobody confirmed that the copied text was the whole key. gitleaks 8.30.1 knows two shapes of a Claude key only: `sk-ant-api03-` and `sk-ant-admin01-`. The provider's page on authentication gives no prefix for any kind of key. So both hooks let this key pass, in a file and in a commit message. A rule for it was planned, and the owner dropped it. Three things limit the damage: the workspace spend limit of US$5 a month, the password manager that holds the key until a slice needs it, and the local `.env` file, which git ignores. Nobody checked whether GitHub push protection knows this kind of key.
- **No real Neon URL and no real Turnstile key was checked (owner, 2026-12-04).** The owner dropped the real-secret check before a run on those three values. So rule 1 and rule 2 are proved against strings that the tests build, and against no real secret. The prefix and the two lengths of rule 2 stay an assumption. The check ran on the real Claude key only, twice on 2026-11-30, and both runs gave "not blocked".
- **The deny entry for the MCP tool is not tested (owner, 2026-12-04).** The entry names the tool by the server name `neon`, so it does not cover the same server under another name. No session has run the tool against the entry, because the server needs the owner's sign-in. The rule of `CLAUDE.md` on secret values covers what the entry does not.
- **What the real-secret check does not prove.** It scans the secret alone on one line. A rule that needs a certain character after the value can still miss the same value in a file. gitleaks reads a pipe in parts, so a secret that is longer than 25,000 bytes, or that holds an empty line, can sit on a cut. The check that the shell's own `printf` exists has no test case, because every shell of the test machine has one.

## 9. High-risk mark

Yes. The slice touches a guard (both hooks, the gitleaks config, the tests of the hooks, the agents' settings file) and privacy (secrets). It also touches money (the spend limit on real API spend).
