# M0-1. First push

Slice: M0-1 ([M0 cut](../cuts/m0.md)).

Approved by the owner on 2026-11-29. Revised on 2026-11-29 after the review agent's first round; the owner approved the revision on 2026-11-29. Revised again on 2026-11-29 after the second round, and a third time after the third round, as the owner directed. The owner chose no fourth review round.

This slice has no application code. It uses none of the three commands and has no tickets ([plan.md](../../plan.md) section 9.3).

## 1. Observable result

The repository `chromist-warehouse` is public on GitHub under the owner's account. `main` holds five small commits. The seven checks of plan.md section 7 pass. The branch rule on `main`, GitHub secret scanning and push protection are on.

## 2. Problem statement

A reviewer cannot see the project, and the commit history is part of the evidence. The history is permanent once it is public, so a secret, a personal detail or a name that later changes must never enter it.

## 3. Solution

The repository goes public once, after seven checks pass and the owner gives a yes. A hook blocks any commit that contains a secret, from the first commit.

## 4. User stories

1. As a reviewer, I want a README that says what works today, so that I do not expect a running shop.
2. As a reviewer, I want to read the plan, the glossary and the ADRs, so that I can judge the owner's decisions.
3. As a reviewer, I want to know how coding agents were used, so that I can weigh the evidence fairly.
4. As a reviewer, I want a licence, so that I know what I may reuse.
5. As the owner, I want every commit scanned for secrets, so that no key reaches the public history.
6. As the owner, I want no personal detail in any file, so that the repository says nothing about who I am.
7. As the owner, I want `main` protected, so that every later change arrives through a pull request.

## 5. Implementation decisions

- **Hook mechanism (owner, 2026-11-29).** A tracked script in `.githooks/` runs gitleaks on the staged changes. `git config core.hooksPath .githooks` turns it on, once per clone. The pre-commit framework was the other option; it needs two installs. The M1 opening decision on Python service internals may revisit this.
- **The hook fails closed.** When gitleaks is not installed, the hook blocks the commit.
- **Two scans.** The hook ignores `gitleaks:allow` comments and the `GITLEAKS_CONFIG` variables. It blocks the commit when a `.gitleaks.toml` or a `.gitleaksignore` file exists at the repository root or is staged there. Scan 1 writes the staged changes as plain text to a temporary file and reads that file with `gitleaks stdin`, so a git attribute, a colour setting, a diff driver or a NUL byte does not hide content from it. Scan 2 is `gitleaks git --pre-commit --staged`. The review agent measured that scan 1 can miss a token at a read boundary in a diff over about 125 KB; the assistant's own sweep of 800 offsets did not reproduce the miss, and scan 2 stays as a cheap second net. The hook blocks the commit when either scan finds a leak. The review agent found these gaps in the earlier versions of the hook.
- **What the hook cannot do.** It catches an accident. It does not run for `--no-verify`, a changed `core.hooksPath`, a rebase, `git am` or a merge made on GitHub. It does not read commit messages. It sees only the pointer of a file that Git LFS stores. It misses a secret in text that is not UTF-8, in compressed or encoded content, and in a format that gitleaks has no rule for; a Postgres URL with a password and a Turnstile secret key are two such formats. It has no allow path, so a test fixture builds a token-shaped string at runtime. GitHub push protection is the second line.
- **Guard work moved to M0-2 (owner, 2026-11-29).** A tracked gitleaks config with rules for those two formats, and a `pre-push` hook that scans every new commit and its message, open M0-2 before any key exists ([M0 cut](../cuts/m0.md)).
- **Ignore rules.** `.gitignore` lists `.scratch/`, the usual secret files (`.env` files, `.envrc`, `.dev.vars`, `secrets.json`, key and certificate files), the local Claude Code files, local tool folders and `.DS_Store`.
- **Commit identity.** The repository's own git config holds the owner's handle and the GitHub noreply address, so a change to the global config cannot leak another address. An environment variable or `--author` can still override it; check 7 catches that.
- **Rules for coding agents.** `CLAUDE.md` and `docs/agents/` come from the setup of the three commands. `docs/agents/README.md` holds the licence notice of the templates.
- **Licence holder (owner, 2026-11-29).** The MIT licence names the owner's GitHub handle and holds no real name.
- **The README until M11.** It holds the headline, the status table, the public disclosure, the parody notice and the links (plan.md section 7). The status table starts with no row.
- **The two logs.** `docs/learning/rejected-diffs.md` and `docs/learning/bugs-caught.md` start as empty tables.
- **ADR 0002 (owner, 2026-11-29).** The owner keeps the text that the assistant drafted, unchanged. plan.md section 9 records that ADR 0002 is the one ADR that the owner did not write.
- **Commit order.** Five commits on `main`, in the order that plan.md section 9.3 gives:
  1. `.gitignore` and the gitleaks hook. Subject: `chore: guard the history against secrets`.
  2. `LICENSE`. Subject: `chore: add the MIT licence`.
  3. `README.md`. Subject: `docs: add the README`.
  4. `plan.md`, `CONTEXT.md`, `CLAUDE.md` and `docs/` without the cut and the spec. Subject: `docs: add the project documents`.
  5. The M0 cut and this spec. Subject: `docs: open milestone M0`.
- **Commit trailers.** Each of the five commits carries `Slice: M0-1` and a `Co-Authored-By` trailer that names the model that made the commit.
- **The GitHub repository.** Public, named `chromist-warehouse`, created only after the owner's yes. Its description holds no personal data.
- **After the push.** The branch rule is a repository ruleset on `main`. It requires a pull request, with no required approval, because GitHub does not let an author approve their own pull request. It blocks force pushes and deletion. Its bypass list is empty, so it also binds the owner's account, under which every agent acts. Secret scanning and push protection go on.

## 6. Testing decisions

Each check is recorded as pass or fail before the owner's yes.

| Check | What it proves | Expected result |
|---|---|---|
| 1. Names | No name that will change enters the history | Settled by the owner on 2026-11-29 |
| 2. Plan read and ADR 0002 | The owner read the plan, and ADR 0002 exists | The owner confirmed the read-through, and adopted ADR 0002 unchanged, on 2026-11-29 |
| 3. Links | No link points outside the repository, and `.gitignore` lists `.scratch/` | Every relative link resolves to a tracked file |
| 4. Personal data | No real name, email, other personal detail or local path is in any file | The sweep finds nothing |
| 5. Secrets | The hook is on before the first commit, and a full scan passes | `core.hooksPath` is `.githooks`, and the hook file is executable. In a scratch repository the hook blocks a planted fake secret, also behind an allow comment, a config file, an ignore file, a config variable, a git attribute, a colour setting, a diff driver and a NUL byte; a clean commit passes. `gitleaks dir --ignore-gitleaks-allow` over a copy of the public files alone finds no leak |
| 6. Files | `README.md` and `LICENSE` exist | Both exist |
| 7. Commit email | Every commit uses the GitHub noreply address | `git log --format='%an %ae %cn %ce'` shows only the handle and that address, for the author and the committer of all five commits |
| Before the push | The five commits hold exactly the reviewed files and no secret | `main` has five commits. Each commit holds the files that section 5 gives it. The blob id and the mode of every file in the tree of `main` (`git ls-tree -r`) equal the `git hash-object` id and the mode recorded for the reviewed file. No commit holds a `.gitattributes` file, and `.git/info/attributes` and `core.attributesFile` are absent. `git log` shows the five subjects and both trailers. Three scans find no leak, each with `--ignore-gitleaks-allow`: `gitleaks git` over the history, `gitleaks dir` over a `git archive` export of `main`, and `gitleaks stdin` over the commit messages |
| After the push | The protections are on | The ruleset is active, targets the default branch and has an empty bypass list. The rules that GitHub reports for `main` (`gh api repos/<owner>/chromist-warehouse/rules/branches/main`) hold the pull request rule, the blocked force push and the blocked deletion. The repository's `security_and_analysis` settings show secret scanning and push protection on. No test push is made |

The review agent reads every file before the push. The owner reads the hook script and the result of the personal-data sweep, then gives the yes.

## 7. Out of scope

- Any spike code, any application code and CI.
- The tracked gitleaks config and the `pre-push` hook; they open M0-2.
- The M0 row of the README status table; it rides in M0-9.
- The final name clash check; it runs in M11.

## 8. Further notes

- `main` does not exist before the first push, so this slice uses no pull request.
- After this push every change uses a pull request.

## 9. High-risk mark

Yes. The slice touches privacy (the personal-data sweep, secrets) and a guard (the gitleaks hook).
