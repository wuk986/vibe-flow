---
name: work
description: Work a kanban issue end to end - worktree, plan, test-first implementation, deterministic gate, risk-based review, PR, CI checks, move to Review.
---

# work

Takes one issue from `Backlog` (or back from `Review` with feedback) to `Review`: gate green, reviewed, PR open, documented on the issue. You are the **orchestrator**: you manage the board, user communication, `cli/vf.py`, and roles (`../../roles/`). Work autonomously; stop only where a step says **ask** or **end**. Whenever you **ask** the user (open `QUESTIONS`, issue picker, dirty worktree, parallel conflict), always use the harness's interactive question dialog with concrete options and `(Recommended)` first (`CONVENTIONS.md`). Every run past step 1 ends with a verdict (step 8).

## Tiers & risk matrix

Read `../../references/models.md` first: **discover the active harness's available models and effort levels**, pick the most efficient model per tier (`fast`, `standard`, `strong`, `frontier`), and **always pass model + effort explicitly** when spawning workers/subagents (never leave `--model` unset to fall back to an expensive default).

| Risk | Planner (`roles/planner-work.md`) | Worker (`roles/worker.md`) | Intermediate review (`roles/reviewer-work.md`) | Final review R1 & R2 (`roles/reviewer-work.md`) |
|---|---|---|---|---|
| `low` | none on fast path, else `strong` (medium) | `fast` (docs/trivial chore) or `standard` (low/medium) | none | `standard` (`light`, low/medium) |
| `normal` | `strong` (delta-check if Approach exists) | `standard` (medium) | none | `strong` (`full`, high) |
| `high` | `strong` (high/max) | `standard` (medium/high) | `standard` (`light`, medium) | `frontier` (`full`, high); fallback: `strong` (`full` + `checklist`, high) |

- **Reviewer floor:** once the worker has escalated to `strong`, every subsequent review runs on at least `strong`.
- **Escalation (once per run):** `standard` -> `strong`, or `strong` -> higher effort. Triggers: `vf gate` red twice for the same `Reason`, same finding ID open in two consecutive reviews, or `BLOCKED` (unless user info is needed -> ask user). A second trigger after escalation -> end with `❌` (step 8).
- **Deterministic checks:** never spawn an LLM helper for gate, scope, diff, or CI polling — always call `python <root>/cli/vf.py`.

## 1. Pick the issue

1. **Load context**: read `../../CONVENTIONS.md`, run `python <root>/cli/vf.py config`, read `../../forges/<forge>.md`.
2. No issue number given -> list `Backlog` issues (`vf board list --status Backlog`) and ask which one.
3. Read the issue (body, labels, comments). Closed or `Done` -> stop and say so.
4. `Depends on: #<m>` names an open issue -> stop and name it.

## 2. Prepare

Worktree `<wt>` is `../<repo>.worktrees/<n>-<slug>` (or the active Orca worktree if running inside Orca.dev). Run all git and role commands in `<wt>`.

1. Fetch remote branches. Note any other `In Progress` issues in one line.
2. If `<wt>` exists -> **resume**: check `git status` (uncommitted user changes -> ask first); pull `--ff-only` if upstream exists. Read saved run state via `vf state get --worktree <wt>`.
3. If `<wt>` does not exist: if branch `<n>-<slug>` exists locally/remotely -> `git worktree add <wt> <n>-<slug>`; else -> `git worktree add --no-track -b <n>-<slug> <wt> origin/<default>`.
4. Install dependencies in a new worktree if `test`/`lint` requires them. Never copy untracked local secrets (`.env`) without asking.
5. Copy any listed *Assets* not yet committed into `<wt>` and commit: `#<n>: Add assets`.
6. If feedback was passed -> post comment *Feedback from manual check*.
7. Set status to `In Progress` (`vf board status`) and record `vf state set --worktree <wt> issue=<n> risk=<class> step=plan`.

## 3. Plan

Start from the issue's `risk/` label (may only be raised, never lowered).

- **Continue** (resume without feedback on a branch with commits beyond `origin/<default>`, e.g. after a crash or manual fix): inspect `vf state get --worktree <wt>`. Skip planning and building; run `vf gate`, `vf scope`, then resume review from the recorded `review_round` (or R1 if none).
- **Fast path** (fresh run, `risk/low`, issue already has *Approach*): skip planner. Post compact `PLAN (fast path)` comment and go to step 4.
- **Otherwise**: run `python <root>/cli/vf.py graph status --worktree <wt>` (0 tokens). If `STALE`, refresh via `vf graph update`. If `AVAILABLE`, run `python <root>/cli/vf.py graph query --worktree <wt> "<issue keywords>"` once and pass the graph output + `<root>` to `roles/planner-work.md` (tier `strong`) and `roles/worker.md`. If the planner returns `QUESTIONS`, ask the user and continue it. If it raises risk, update the `risk/` label. Post the plan comment in Kanban language and update `vf state set --worktree <wt> risk=<class> step=build`.
- **Parallel conflict check (0 tokens)**: run `python <root>/cli/vf.py conflicts --worktree <wt> --plan-file <plan-tmp>`. If it reports overlapping files with another active worktree, warn the user and ask whether to proceed or wait for the other issue.

## 4. Build & deterministic gate

1. Run `roles/worker.md` (tier `standard`) with the plan (or fast-path criteria), *Approach*, and the configured `context` file (`docs/app-context.md`). If the change alters app architecture or invariants, update the `context` file in the same branch.
2. Run **gate**: `python <root>/cli/vf.py gate --worktree <wt>`.
   - `RED` -> pass the compact `Reason` + `Failures` back to the worker, then run `vf gate` again (escalate once if the same `Reason` repeats twice).
3. Gate `GREEN` -> fetch, then run `python <root>/cli/vf.py scope --worktree <wt> --plan-file <plan-tmp>`. Pass the scope output, any `vf gate` `Warnings:` (file size, security & duplication), and any `Security-Review: REQUIRED` line to the reviewers. Update `vf state set --worktree <wt> step=review review_round=1`.

## 5. Review

Run `roles/reviewer-work.md` per the risk matrix above (always inspecting `vf diff`, never raw lockfiles/binaries).

- **On-demand security reviewer (`roles/reviewer-security.md`):** spawn in parallel with R1 (`strong` on `low`/`normal`, `frontier` on `risk/high`; `recheck` in R2 only if open `sec-*` must-fix findings remain) **only** when triggered by: `risk/high`, a `security` label, planner `Security-Review: required`, or `vf gate` `Security-Review: REQUIRED`. Skip completely otherwise (0 tokens).

1. **Intermediate review** (`risk/high` only) -> worker fixes must-fix findings -> `vf gate`.
2. **Final review R1** (`reviewer-work.md` + optional on-demand `reviewer-security.md`): clean -> step 6. Must-fix findings -> worker fixes -> `vf gate` -> update `vf state set --worktree <wt> review_round=2`.
3. **Final review R2** (`recheck` on open finding IDs only): clean -> step 6.
4. Must-fix still open after R2 -> stop: post those findings (ID, `file:line`, problem), keep `In Progress`, end with `❌` (step 8). No R3.

Only must-fix findings go to the worker; keep suggestions for hand-over. On `CRITICAL`, raise label to `risk/high`, comment why, and restart final review from R1 on the `high` row. Verify `git status` is clean after every review.

## 6. Update and verify

1. Fetch and merge `origin/<default>` into `<wt>`. On conflict -> `git merge --abort`, list conflicting files, keep `In Progress`, end with `❌`.
2. Run `python <root>/cli/vf.py gate --worktree <wt>` (automatically reuses `gate.ok` if `DIFF_HASH` is unchanged). If `RED` after worker fixes -> keep `In Progress`, end with `❌`.

## 7. Hand over

1. Push from `<wt>`: `git push -u origin <n>-<slug>`. Create PR if missing (title = issue title, body = `Closes #<n>` + one sentence).
2. **CI checks (single process)**: run `python <root>/cli/vf.py wait-checks --worktree <wt> --pr <pr>`. It returns `PASSED`, `FAILED`, `PENDING`, or `NO_CI` plus `Mergeable:`.
3. Post the hand-over comment in Kanban language (first line = verdict from step 8, followed by *Changes*, *Tests*, *Manual check* with `<wt>` and verbatim CLI outputs for runnable steps, *Models/Tiers*, *Graph* status — e.g. `active (cli/json-fallback)` | `unavailable` | `off`, and optional *Notes*).
4. Verdict `✅` or `⏳` -> set status to `Review`. Verdict `❌` -> keep `In Progress`.

## 8. Verdict

Write exactly one verdict line (in Kanban language) as the first line of the hand-over/stop comment and of your final message:

- `✅`: gate green on final commit, no open must-fix, up to date with default branch, PR open & mergeable, checks `PASSED` or `NO_CI`, runnable manual steps passed -> `✅ Ready for done #<n> after your manual check: <not-run steps or "all steps passed">`
- `⏳`: same as `✅` except checks `PENDING` -> `⏳ Almost ready: checks still running (<names>). done #<n> will re-check before merging.`
- `❌`: anything else -> `❌ Not ready: <reasons>. Next: <concrete next move>`

Include the PR link and `<wt>` path. **Never run `done` yourself.**
