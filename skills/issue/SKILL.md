---
name: issue
description: Plan a kanban issue from the user's description (duplicates, analysis, open questions, goal, criteria, approach, risks) and create it in Backlog.
---

# issue

Turns the user's description into a checkable, planned issue on the board before any coding starts.

## Steps

1. **Load context**: read `../../CONVENTIONS.md` and run `python <root>/cli/vf.py config`, then read `../../forges/<forge>.md`.
2. **Duplicates**: search open issues (adapter: Find duplicates); show any likely duplicate and ask before continuing.
3. **Analyze**:
   - **Graph pre-fetch (0 tokens):** run `python <root>/cli/vf.py graph status`. If `AVAILABLE`, run `python <root>/cli/vf.py graph query "<topic keywords>"` once and pass the output (plus `<root>`) to the planner so it starts from the code graph instead of broad greps. If `UNAVAILABLE` (and not `OFF`), note this clearly in one line to the user (`Graph: missing — run 'vf graph update' or set 'graphify: off'`) instead of staying silent.
   - For an obvious small `chore` (1–2 files, no behavior change, `risk/low`): draft the `ANALYSIS` directly in the orchestrator (skip spawning a `strong` planner to save tokens).
   - Otherwise: run `../../roles/planner-issue.md` (tier `strong`). If it returns `QUESTIONS`, present all of them together in the harness's interactive question dialog (with the planner's options and `(Recommended)` first; see `CONVENTIONS.md`) and continue the same planner with the user's answers until it returns `ANALYSIS`.
4. **Draft** (in Kanban language):
   - **Title**, **Type**, **Area**.
   - **Body**: *Goal*, *Acceptance criteria*, *Out of scope*, *Approach*, *Risks* (omit empty sections), plus *Assets* (repo-relative paths) and `Depends on: #<m>` if applicable.
   - **Milestone**: only if the user named one.
5. **Confirm**: show the full draft, labels, risk estimate with reason, and any proposed split. Wait for the user's OK or edits.
6. **Create**: on OK, create any approved new `area/` label or milestone, create the issue(s) with type, area, and `risk/` labels, and set status to `Backlog` (`vf board status`).
7. **Report** the issue numbers and URLs.
