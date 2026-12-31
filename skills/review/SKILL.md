---
name: review
description: Review one issue, a topic, or the whole project against the board - criteria, regressions, code quality, bottlenecks - and draft confirmed follow-up issues.
---

# review

Audits board claims against actual code and tests without changing code. Result: a `Review:` issue with the report and, after user OK, Backlog follow-up issues.

## Tiers

Read `../../references/models.md` first: discover available models & effort levels in the active harness, pick the most efficient model per tier, and pass model + effort explicitly (never rely on expensive harness defaults):
- **Planner** (`../../roles/planner-review.md`): `strong`
- **Auditors** (`../../roles/reviewer-project.md`, mode `audit`; and `../../roles/reviewer-security.md`, mode `audit` for the `Security` area): `standard` (`strong` for `Security`), up to 6 areas in parallel
- **Verifier** (`../../roles/reviewer-project.md`, mode `verify`): `strong` (fallback `frontier` or `strong` with checklist)
- **Facts & Gate**: 0-token CLI (`python <root>/cli/vf.py`) — no LLM helper.

## 1. Scope

1. **Load context**: read `../../CONVENTIONS.md`, run `python <root>/cli/vf.py config`, read `../../forges/<forge>.md`.
2. Argument selects scope: `#<n>` (issue + `Depends on`), text (topic), or empty (whole project).
3. **Earlier reviews**: check open issues starting with `Review:`. If any exist, ask whether to finish them first or continue (continuing treats their findings as *known*).

## 2. Prepare

1. Fetch. Create detached review worktree `<wt>` at `../<repo>.worktrees/review-<yyyymmdd-hhmm>` on `origin/<default>`.
2. Create `<tmp>` at `<wt>-tmp` beside `<wt>` (nothing is written inside `<wt>`).
3. For any in-scope issue currently in `Review`, add `<wt>-<n>` detached at `origin/<branch>`.
4. Install dependencies in worktrees where tests will run (never copy `.env` without asking).

## 3. Facts (single pass, 0 LLM tokens)

Run in parallel:
- `python <root>/cli/vf.py gate --worktree <wt> --force` (regression baseline; a red gate is a finding, review continues).
- `python <root>/cli/vf.py board-facts --scope "<scope>" --out-dir "<tmp>"` — fetches all in-scope issues **once**, writes their full text + comments to `<tmp>/issues/<n>.md`, and computes all board/flow metrics deterministically.
- `python <root>/cli/vf.py graph status --worktree <wt>` and (if `AVAILABLE`) `python <root>/cli/vf.py graph summary --worktree <wt>` — passes top hub modules directly to planner & auditors.

Do **not** re-read every issue in the orchestrator; pass `<tmp>/issues/` to the roles. Add any missing `<wt>-<n>` worktrees discovered by `board-facts`.

## 4. Plan

Run `roles/planner-review.md` (tier `strong`) with scope, `vf gate` output, `vf board-facts` output, `<tmp>/issues/`, known findings, and worktree paths. Present any `QUESTIONS` (and the final `REVIEW PLAN` confirmation) via the harness's interactive question dialog with concrete options and `(Recommended)` first (`CONVENTIONS.md`).

## 5. Review issue

Create a `Review: <scope> (<yyyy-mm-dd>)` issue (labels `chore`, `risk/low`, **no status**) with the confirmed plan, reviewed commit SHA, and `<wt>` path.

## 6. Audit

Run one auditor per plan area (in parallel where supported), passing only the area's `<tmp>/issues/<n>.md` files: use `roles/reviewer-security.md` (`audit`, tier `strong`) for any `Security` area and `roles/reviewer-project.md` (`audit`, tier `standard`) for all other areas.

## 7. Verify

Run `roles/reviewer-project.md` (`verify`, tier `strong`) with all auditor reports, plan, CLI reports, known findings, and worktrees. It verifies findings against code, merges duplicates, and classifies them into `issue`, `recommendation`, `outside`, or `known`.

## 8. Report

Post the report comment on the review issue in Kanban language:
- First line: `✅ No findings: <scope> matches the board.` or `⚠️ <n> findings (<m> must-fix): <areas>.`
- Sections: *Board vs. code*, *Regression*, *Code quality*, *Bottlenecks*, and (if non-empty) *Recommendations*, *Unverified*, *Outside*, *Known*, *Models/Tiers*, *Graph*.

## 9. Follow-up issues

Show drafted issues and recommendations to the user. On OK, create confirmed issues in `Backlog` (each with `Found in review #<review issue>`), post the list on the review issue, and close it.

## 10. Clean up

Remove `<wt>`, all `<wt>-<n>`, and `<tmp>` (ask before `--force` if any worktree is dirty). Remove `../<repo>.worktrees` if empty. Report review URL, verdict line, and created issue numbers.
