# vibe-flow conventions

Shared reference for the vibe-flow skills (`setup`, `issue`, `work`, `done`, `review`). The forge is the source of truth: the issue, plan, work done, and manual test instructions live there.

## Root & CLI

`<root>` is the directory containing this `CONVENTIONS.md` file (two levels above each `skills/<name>/SKILL.md`).
All deterministic checks run through `python <root>/cli/vf.py` (Python 3 stdlib only, cross-platform, 0 LLM tokens).

## Load context

Every skill except `setup` starts here:

1. Run `python <root>/cli/vf.py config` (reads `.vibe-flow.yml`, with fallback to `## vibe-flow` in `AGENTS.md` or `CLAUDE.md`). Missing or incomplete -> stop and tell the user to run `setup`.
2. Read `<root>/forges/<forge>.md`. Every issue, label, board, and PR operation goes through it.
3. Owner, repo, and host come from `git remote get-url origin`.

## Project config (`.vibe-flow.yml`)

Written by `setup`, read by `vf config` and all skills:

```yaml
forge: github          # github | forgejo | gitea
board: 4               # GitHub project number, or none
context: docs/app-context.md  # concise (<=80 lines) big-picture app context
test: "pytest"         # full test suite command
lint: "ruff check ."   # lint command, or none
max_file_lines: auto   # auto (language defaults) | <number> | none; optional: max_file_lines_ext: py=350, tsx=250
dupe_min_lines: 8      # 0-token copy-paste soft warning threshold (normalized lines), or none
security_audit: none   # optional dep audit run when manifests change (e.g. npm audit --audit-level=high, cargo audit, pip-audit)
security_paths: ""     # optional extra path tokens triggering on-demand reviewer-security (e.g. vault, kms)
serial_gate: false     # true to queue vf gate across parallel worktrees (shared port/DB)
kanban_language: English
commit_language: English
```

## File size limits (readability & maintainability)

`vf gate` (and standalone `vf size`) automatically guards changed code files against language-aware defaults at 0 LLM tokens:
- **UI components** (`.tsx`, `.jsx`, `.vue`, `.svelte`, `.astro`): **300 lines**
- **Compact/scripting languages & styles** (`.py`, `.ts`, `.js`, `.go`, `.rb`, `.kt`, `.php`, `.sh`, `.ps1`, `.css`, `.scss`, ...): **400 lines**
- **Verbose/statically typed languages** (`.cs`, `.java`, `.rs`, `.c`, `.cpp`, `.h`, `.swift`, `.dart`, `.scala`, `.zig`, `.xaml`): **500 lines**
- **Auto-excluded:** test files (`tests/`, `*_test.*`, `*.spec.*`, `*Tests.*`), migrations, generated/minified/vendor files, and non-code files (`.md`, `.json`, `.yml`).
- **Two-stage + Ratchet:** >=80% prints a soft warning (keeps `GREEN`, signals reviewer to check modularity); >100% fails `vf gate` (`RED`). Existing oversized files are grandfathered and only fail if they **grow** further. Override via `max_file_lines` or `max_file_lines_ext` in `.vibe-flow.yml`.

## Code reuse & duplication (Rule of Three)

- **Prevent before coding:** list key reusable helpers/services in `Shared Building Blocks` inside `docs/app-context.md` (within the <= 80-line budget). `planner-issue` and `planner-work` emit a `Reuse:` line so workers reuse existing modules first.
- **0-token net (`vf dupes`):** Stage 5 of `vf gate` scans changed code files against the repo (language-agnostic normalized windows, default `dupe_min_lines: 8`, excluding tests/migrations/generated files) and emits **soft warnings** only (never hard `RED`) to the reviewer.
- **Rule of Three:** reuse existing code first, avoid premature abstractions for 1–2 slightly different cases, and consolidate once logic repeats a third time (or during `/review`).

## On-demand security review (`roles/reviewer-security.md`)

To keep normal issues token-efficient (0 extra tokens on 80–90% of issues) while giving sensitive changes a dedicated attacker-mindset audit, `roles/reviewer-security.md` runs in parallel with `reviewer-work.md` **only** when triggered by:
- `risk/high` or a `security` label,
- planner `Security-Review: required`, or
- `vf gate` / `vf security` emitting `Security-Review: REQUIRED` (sensitive paths like `auth`/`payment`/`session`/`crypto`/`sql`, dangerous code patterns, or changed dependency manifests).

## App context (big picture)

Every role (`planner-*`, `worker`, `reviewer-*`) reads the configured `context` file (default `docs/app-context.md`, template in `<root>/references/app-context-template.md`) **before** analyzing, coding, or reviewing an issue. Keep it under ~80 lines so it preserves whole-app coherence without burning tokens. If an issue changes architecture or invariants, update the context file in the same PR.

## Parallel agents

Multiple agents (across any mix of harnesses) may work on separate issues simultaneously:
- Each issue runs in its own worktree (`../<repo>.worktrees/<n>-<slug>` or Orca worktree) with isolated `vf state` and `gate.ok` inside its own git-dir.
- Before building, `work` runs `vf conflicts` to detect file overlaps with other active worktrees; prefer disjoint files for parallel issues.
- If tests share an exclusive resource (port, local DB, hardware), set `serial_gate: true` in `.vibe-flow.yml` so `vf gate` queues automatically via a lockfile while agents still plan and code in parallel.

Project-wide rules (board discipline, user files, `PRINCIPLES.md`) live as a short 5-line block in `AGENTS.md` (and optional `@AGENTS.md` in `CLAUDE.md`) — no harness-specific `SessionStart` hook is required.

## Board

Four statuses in order. On GitHub, status lives in the Projects v2 column. On Forgejo and Gitea, status lives in one `status/` label per open issue, and `Done` is the closed issue.

| Status | Set by | Meaning |
|---|---|---|
| Backlog | `issue` | Described, not started |
| In Progress | `work` | Being worked on |
| Review | `work` | Gate green, reviewed, PR open, waiting for manual check |
| Done | `done` | User checked it; squash-merged and closed |

Several issues may sit in `In Progress` in parallel, each in its own worktree. A withdrawn issue is closed without a merge and removed from the board. A `Review:` issue from `review` never gets a status.

## Assets

Files belonging to an issue (mockups, screenshots) are listed under *Assets* with repo-relative paths. `work` copies them from the main checkout into the issue worktree and commits them on the issue branch.

## Labels

- **Type** (exactly one): `bug`, `feature`, `chore`. Decides the test strategy in `work`.
- **Area** (zero or more): `area/<topic>`. Reuse existing labels; propose new ones only with user OK.
- **Risk** (exactly one): `risk/low`, `risk/normal`, `risk/high`.
- **Status** (Forgejo/Gitea only): `status/backlog`, `status/in-progress`, `status/review`.
- **Milestone** (optional): set only when the user names one.

| Label | Description |
|---|---|
| `bug` | Existing behavior is wrong |
| `feature` | New or changed behavior |
| `chore` | No behavior change |
| `risk/low` | Risk class low: fast path, one light review |
| `risk/normal` | Risk class normal: full review |
| `risk/high` | Risk class high: full review with failure modes |
| `status/backlog` | Status: described, not started |
| `status/in-progress` | Status: being worked on |
| `status/review` | Status: waiting for the manual check |

## Risk

1. `issue` sets `risk/<class>` after user confirmation. The user may change it anytime.
2. `work` starts from the label and may only **raise** it (never lower it).

Criteria:
- **high**: security, auth, permissions, secrets; data model, migrations, data loss; concurrency, caching, transactions; breaking public interface changes; or large diff (~10+ files or multiple modules).
- **low**: `chore` or small mechanical change with no behavior change.
- **normal**: everything else.

## Language

- Board text (issue title/body, comments, PR title/body) and user messages: **Kanban language**.
- Commit messages and branch slugs: **Commit language**.
- Code, identifiers, and code comments: match the existing codebase.

## User interaction & guided questions

Whenever a skill needs input, a decision, or confirmation from the user (open planner `QUESTIONS`, issue/language/forge selection, duplicate check, parallel conflict warning, dirty worktree, review plan/follow-ups):

1. **Always use the harness's interactive question dialog** (e.g. `ask_question` in Antigravity, `AskUserQuestion` in Claude Code, or the active harness's equivalent modal/picker) so a structured window with the question and clickable answer options is shown.
2. **Guide the user clearly:**
   - Provide **2–4 concrete, self-explanatory options** per question (the UI adds a free-text "Other" option automatically).
   - Put the **recommended option first**, prefixed with `(Recommended)` and a brief reason in the question or option text.
   - **Batch** related open questions into a single dialog call instead of asking one by one.
3. **Fallback (harnesses without a dialog tool):** render a compact numbered list with `(Recommended)` as option `1` so the user can reply with just a number.

## Roles & harness execution

Roles live in `<root>/roles/` and use abstract **capability tiers** (`fast`, `standard`, `strong`, `frontier`) defined in `<root>/references/models.md`:
- **Multi-agent harnesses** (Claude Code, Antigravity, Orca.dev, OpenCode, etc.): spawn the role as a subagent using the harness's native subagent tool, passing the role file's instructions and mapping its tier to the configured model. Continue an active subagent instead of spawning a duplicate.
- **Single-agent harnesses / single local model**: follow the single-agent fallback in `<root>/references/models.md` (run phases sequentially with an explicit perspective switch before review).

## Git & run state

- Branch per issue: `<n>-<slug>`, e.g. `12-login-timeout`.
- Worktree per issue: `../<repo>.worktrees/<n>-<slug>` (or an Orca-managed worktree when running inside Orca.dev). The main checkout stays untouched.
- Per-worktree run state and `gate.ok` are stored inside the worktree's git-dir via `vf state` / `vf gate`, so `git status` stays clean and any harness can resume mid-run.
- Commits: `#<n>: <imperative summary>`, small steps; `done` squash-merges them.
- Pass multi-line text (bodies, comments) to CLI/API calls through a temp file outside the repo, never inline.
