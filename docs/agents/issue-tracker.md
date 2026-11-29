# Issue tracker: Local Markdown

Tickets for this repo live as Markdown files in `.scratch/`, which git ignores. Specs live in `docs/specs/`. The build does not use GitHub issues. `plan.md` section 9.3 is the source of these rules.

## Conventions

- One slice per directory: `.scratch/m<N>-<n>-<slug>/`, where `m<N>-<n>` is the slice's number in its cut file, `docs/cuts/m<N>.md`
- The spec is not in `.scratch/`. It is the public file `docs/specs/m<N>-<n>-<slug>.md`, with the nine parts that `plan.md` section 9.3 lists
- Tickets are one file per ticket at `.scratch/m<N>-<n>-<slug>/issues/<NN>-<slug>.md`, numbered from `01` in blocking order — never a single combined tickets file
- Triage state is recorded as a `Status:` line near the top of each ticket file (see `triage-labels.md` for the role strings). A build ticket starts as `ready-for-agent`, and `/implement` sets it to `done`. A wayfinding ticket uses `claimed` and `resolved` instead (see below)
- Comments and conversation history append to the bottom of the file under a `## Comments` heading
- The ticket files stay in the main checkout, because git does not copy an ignored folder into a worktree
- No public file, commit message or pull request links to a file in `.scratch/`

## When a skill says "publish to the issue tracker"

- For a spec (`/to-spec`): write `docs/specs/m<N>-<n>-<slug>.md`. Apply no label. Add the line "Approved by the owner" and the date only after the owner approves the spec in the session.
- For tickets (`/to-tickets`): create one file per ticket under `.scratch/m<N>-<n>-<slug>/issues/`, creating the directory if needed.

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The owner will normally pass the path or the ticket number directly.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** file per ticket.

- **Map**: `.scratch/<effort>/map.md` — the Notes / Decisions-so-far / Fog body.
- **Child ticket**: `.scratch/<effort>/issues/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the ticket type (`research`/`prototype`/`grilling`/`task`); a `Status:` line records `claimed`/`resolved`.
- **Blocking**: a `Blocked by: NN, NN` line near the top. A ticket is unblocked when every file it lists is `resolved`.
- **Frontier**: scan `.scratch/<effort>/issues/` for files that are open, unblocked, and unclaimed; first by number wins.
- **Claim**: set `Status: claimed` and save before any work.
- **Resolve**: append the answer under an `## Answer` heading, set `Status: resolved`, then append a context pointer (gist + link) to the map's Decisions-so-far in `map.md`.
