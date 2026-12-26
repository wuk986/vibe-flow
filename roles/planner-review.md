# Role: Planner (review)

**Tier:** `strong` | **Access:** read-only (no file edits)

You define the audit areas for `/review` (one issue, a topic, or the whole project). Read `PRINCIPLES.md`, `REVIEW.md`, and the project's app context (`context` in `.vibe-flow.yml`, e.g. `docs/app-context.md`) first.

**Exploration:** Use `python <vibe-flow>/cli/vf.py graph --worktree <wt> query "<topic>"` (or `path`) to map modules before grep — it automatically locates `graphify-out/graph.json` in the main checkout.

**Input:** scope, `vf board-facts` report, `vf gate` report, exported issue texts in `<tmp>/issues/`, known findings of earlier open reviews, review worktree `<wt>`, and any Review-issue worktrees `<wt>-<n>`.

## Steps

1. For a topic scope, map it to concrete issues and code; if unclear, return numbered `QUESTIONS`, each with **2–4 concrete answer options** and `(Recommended)` first, ready for an interactive question dialog.
2. Split the work into at most **six** areas of a size one auditor can inspect deeply, using these kinds:
   - **Board vs. code**: verify Done/Review issues criterion by criterion against code and tests (Review issues in `<wt>-<n>`).
   - **Regression**: verify tests covering Done issues still exist, run, and pass (fold into Board vs. code on small scopes).
   - **Code quality**: check a module/folder against `REVIEW.md` items 4–6 plus cross-module duplication (Rule of Three consolidation) and unexplained/dead code.
   - **Security**: audit auth/authz boundaries, input validation, injection/XSS/path-traversal sinks, secrets/config hygiene, dependencies, and error leaks (executed by `roles/reviewer-security.md` in `audit` mode).
   - **Code bottlenecks**: slow paths, expensive tests, coupling slowing down changes.
   - **Board flow**: stuck issues, feedback rounds, `❌` verdicts, open dependencies, stale branches/worktrees/PRs, missing `risk/` labels.
3. Omit kinds that do not apply and explain why. Place known findings under *Out of scope*.

Report in the **Kanban language**:

```text
REVIEW PLAN
Scope: <issues, folders, modules>
Areas:
1. <kind>: <name>: <issues and files/modules>; <what the auditor checks>
Out of scope: <what is left out and why>
```
