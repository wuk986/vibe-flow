# vibe-flow

A kanban-driven vibe coding workflow for **any harness and any model** — works with **Antigravity, Claude Code, Codex, Orca.dev, T3 Code, OpenCode, and Herdr**. The forge is the source of truth: issue, plan, work done, and manual test instructions live on GitHub, Forgejo, or Gitea.

```text
issue -> Backlog -> work -> In Progress -> Review -> (manual check) -> done -> Done
                               ^              |
                               └── work <n> <feedback>
```

| Skill | What it does |
|---|---|
| `setup` | Creates `.vibe-flow.yml`, adds the 3-line `AGENTS.md` rule block, sets up board/labels, detects test & lint, configures docs & mandatory `graphify` decision (builds initial graph if enabled) |
| `issue <description>` | Duplicate check, analysis (fast path for small chores, `strong` planner otherwise), open questions, draft -> Backlog with `risk/` label |
| `work [#n] [feedback]` | Worktree + branch, plan/delta-check (or fast path), test-first build, deterministic `vf gate` & `vf scope`, risk-based review on filtered `vf diff`, PR, `vf wait-checks`, hand-over -> Review (`✅` / `⏳` / `❌`) |
| `done [#n]` | After manual check: squash-merge (`#<n>: <title>`), close issue, Done, remove worktree & branch, 0-token doc-update hint |
| `review [#n \| topic]` | Single-pass `vf board-facts` + `vf gate`, parallel area audits, verification, review report, confirmed Backlog follow-ups |
| `docs` | Compact, audience-tailored docs (developers, end users, or both) in repo Markdown and/or the repo's Forge wiki (`markdown` / `wiki` / `sync` / `split`) |

## Install

### All harnesses at once (recommended for Orca, Herdr, T3, Antigravity, Claude Code, Codex, OpenCode)

```bash
git clone https://github.com/wuk986/vibe-flow.git
python vibe-flow/adapters/install.py --scope user             # auto-links into ~/.agents/skills + all detected harnesses (Claude, Antigravity, Codex, OpenCode, Cursor)
# or link into every known harness root (even before installing the agent):
python vibe-flow/adapters/install.py --scope user --agents all
# or per project (links into ./.agents/skills + ./.claude/skills):
python vibe-flow/adapters/install.py --scope project
# check which harnesses have vibe-flow linked (or uninstall from all):
python vibe-flow/adapters/install.py --scope user --status
python vibe-flow/adapters/install.py --scope user --uninstall
```

All links point to the same local clone (symlinks on macOS/Linux, directory junctions on Windows without admin rights), so a single `git pull` updates every agent simultaneously. Antigravity receives a native plugin link (`~/.gemini/config/plugins/vibe-flow` using root `plugin.json`) so all 6 skills load as one namespaced plugin.

### Claude Code only (plugin marketplace)

```bash
claude plugin marketplace add wuk986/vibe-flow
claude plugin install vibe-flow@vibe-flow
```

> **Note:** Claude Code plugins live in Claude's private plugin cache and are not visible to other agents (e.g. Antigravity or Codex in Orca/Herdr/T3). For multi-agent setups, run `adapters/install.py --scope user` instead (or in addition).

Run `setup` **once per project** (regardless of agent) and commit `.vibe-flow.yml` + `AGENTS.md` to your default branch — every agent and worktree shares the same config.

## Project config (`.vibe-flow.yml`)

Created by `setup` (all keys optional with sensible defaults):

```yaml
forge: github                  # github | forgejo | gitea
board: 1                       # GitHub Project number, or `none` (Forgejo/Gitea use status/ labels)
context: docs/app-context.md   # <= 80 lines whole-app context + Shared Building Blocks
test: npm test                 # test command
lint: npm run lint             # lint command or `none`
max_file_lines: auto           # auto (300/400/500) | <number> | none
max_file_lines_ext: rs=650     # optional per-extension overrides
dupe_min_lines: 8              # copy-paste soft-warning threshold, or `none`
security_audit: none           # optional dep audit on manifest changes (e.g. npm audit --audit-level=high)
security_paths: billing,crypto # optional extra sensitive path tokens for Security-Review trigger
serial_gate: false             # true to serialize test runs across parallel worktrees
docs_mode: sync                # markdown | wiki | sync | split (CLI-only Forge wiki via `vf wiki`)
docs_dir: docs                 # repo Markdown directory
docs_language: English         # fallback: kanban_language
graphify: auto                 # auto | required | off (main-checkout lookup + JSON fallback)
kanban_language: English
commit_language: English
```

## Zero-token deterministic CLI (`cli/vf.py`)

Mechanical checks never burn LLM tokens and run identically on Windows, macOS, and Linux (Python 3 stdlib only, zero dependencies):

- `vf config` — reads `.vibe-flow.yml` (with fallback to `AGENTS.md` / `CLAUDE.md`)
- `vf state` — persists per-worktree run state inside git-dir (clean `git status`, crash recovery & cross-harness handoff)
- `vf gate` — runs test + lint + language-aware file-size guard + security guard + duplication guard, extracts compact failures, caches `gate.ok` bound to `DIFF_HASH`
- `vf size` — checks changed code files against language-aware line limits (UI 300, compact/scripting 400, verbose/systems 500; configurable in `.vibe-flow.yml`)
- `vf security` — 0-token secret scanner (blocks leaked keys/`.env`), dangerous-pattern warnings, deterministic `Security-Review: REQUIRED` triggers (sensitive paths/patterns/manifests), and optional `security_audit`
- `vf dupes` — 0-token language-agnostic copy-paste detector (soft warning forwarded to reviewer; default `dupe_min_lines: 8`, excludes tests/migrations/generated files)
- `vf scope` — checks changed files against plan paths
- `vf diff` — produces reviewer diff excluding lockfiles, minified bundles, and binary assets
- `vf conflicts` — detects file overlaps with other active parallel worktrees before coding
- `vf graph` — `status`, `summary`, `query`, `path`, `explain`, `update` for `graphify` (auto-locates `graphify-out/graph.json` in main checkout + `~/.local/bin` discovery + 0-dependency Python JSON fallback + staleness check)
- `vf wait-checks` — polls PR CI checks + mergeability in one process
- `vf board` / `vf board-facts` — optimized GitHub Projects v2 and Forgejo/Gitea REST operations (single-pass issue export for `review`, no browser UI sync)
- `vf docs-check` — 0-token detector for doc-relevant changes (features, CLI/API/UI/config changes) and git-dir baseline tracker for incremental `/docs` updates
- `vf wiki` — 0-token Forge wiki manager (`status`, `pull`, `sync`, `push`) for GitHub, Forgejo, and Gitea (`<origin>.wiki.git` cached inside git-dir, auto-generates `_Sidebar.md`)

Run CLI tests: `python -m unittest discover -s cli -v`

## Whole-app context, reuse, security, docs & parallel agents

- **Big picture (`docs/app-context.md`):** a concise (<= 80 lines) living architecture, invariants & `Shared Building Blocks` doc read by all 8 roles and checked via the reviewer's mandatory `CONTEXT:` line, so individual issues never drift from the app as a whole.
- **Code reuse & Rule of Three (3-pillar guard):**
  1. `Shared Building Blocks` in `docs/app-context.md` + mandatory `Reuse:` line in `planner-issue` / `planner-work` prevent duplication before coding.
  2. `vf dupes` (Stage 5 of `vf gate`) catches cross-file and intra-file copy-paste at 0 tokens as a soft warning for the reviewer.
  3. **Rule of Three** (`PRINCIPLES.md` & `REVIEW.md`): reuse existing abstractions first, avoid premature abstractions for 1–2 cases, consolidate on the 3rd repetition (or during `/review`).
- **On-demand security reviewer (`roles/reviewer-security.md`):** 0 extra tokens on normal issues; runs automatically in parallel with `reviewer-work.md` (with an attacker mindset) only when triggered by `risk/high`, a `security` label, planner `Security-Review: required`, or `vf gate` `Security-Review: REQUIRED` (sensitive paths like `auth`/`payment`/`session`/`crypto`/`sql`, dangerous patterns, or changed manifests). Also powers the `Security` audit area in `/review`.
- **Language-aware file-size limits (`vf gate` / `vf size`):** prevents unbounded file growth at 0 LLM tokens, with automatic exclusions for tests, migrations, and generated files:
  - **300 lines:** UI components (`.tsx`, `.jsx`, `.vue`, `.svelte`, `.astro`)
  - **400 lines:** compact/scripting languages & styles (`.py`, `.ts`, `.js`, `.go`, `.rb`, `.kt`, `.php`, `.sh`, `.css`, `.scss`, ...)
  - **500 lines:** statically typed / systems languages (`.rs`, `.cs`, `.java`, `.c`, `.cpp`, `.h`, `.swift`, `.dart`, `.scala`, `.zig`, `.xaml`)
  - **Two-stage + ratchet:** >=80% prints a soft warning; >100% fails `vf gate` (`RED`). Existing oversized files are grandfathered and only fail if they grow further. Configurable in `.vibe-flow.yml` (`max_file_lines: auto | <number> | none`, `max_file_lines_ext: rs=650, tsx=250`).
- **Parallel agents:** every issue runs in an isolated worktree with its own git-dir state (`vf state` / `gate.ok`), `vf conflicts` catches file overlaps early, and `serial_gate: true` queues test runs cleanly when tests share a port or local database.
- **Guided interactive questions:** all open questions, pickers, and confirmations use the harness's interactive question dialog (`ask_question` / `AskUserQuestion` / equivalent) with 2–4 concrete options and `(Recommended)` first.
- **Compact, gap-free, CLI-only documentation (`/docs` & `PRINCIPLES.md`):** every `README`, `docs/` page, and Forge wiki page stays as compact and informative as possible, free of gaps, and easy to understand; audience (`dev` / `user` / `both`) is always chosen interactively, and wiki sync runs strictly via local CLI (`vf wiki` + `git`, no cloud/browser extensions).

## Roles (`roles/`)

| Role | Default tier | Purpose |
|---|---|---|
| `planner-issue.md` | `strong` | Analyzes a request, asks guided questions, defines `Reuse:` targets, acceptance criteria & risk |
| `planner-work.md` | `strong` | Delta-checks approach in worktree, maps criteria to tests, lists `Reuse:` targets & `Security-Review` trigger |
| `planner-review.md` | `strong` | Splits `/review` into up to 6 parallel audit areas (incl. `Code quality` & `Security`) |
| `worker.md` | `standard` (`fast` for trivial chores) | Implements test-first in the issue worktree, reusing `Shared Building Blocks` |
| `reviewer-work.md` | `standard` / `strong` / `frontier` | Reviews filtered `vf diff` against `REVIEW.md`, `CONTEXT:`, `vf size` & `vf dupes` warnings |
| `reviewer-security.md` | `strong` / `frontier` (**on-demand**) | Attacker-mindset security audit; runs only on risk/path/pattern/manifest triggers (0 tokens otherwise) and for `/review` `Security` |
| `reviewer-project.md` | `standard` (`audit`) / `strong` (`verify`) | Audits project areas against the board and verifies findings before creating follow-up issues |
| `documenter.md` | `fast` (updates) / `standard` (initial) | Writes/updates compact, gap-free, audience-separated docs (`dev` / `user` / `both`) in Markdown and/or the repo's Forge wiki (CLI-only); never edits code |

## Model-agnostic capability tiers & dynamic discovery

Skills and roles never hardcode vendor models. Before spawning workers/subagents, the orchestrator discovers available models and effort levels in the active harness (or reads `~/.config/vibe-flow/models.yml`), maps the four abstract tiers (`fast`, `standard`, `strong`, `frontier`) to the most cost- and token-efficient available model, and always passes `--model` + effort explicitly. Includes a single-agent fallback in [references/models.md](references/models.md).

## Requirements

- **Python 3.9+** (stdlib only) and **Git**
- **GitHub:** `gh` CLI with `repo` and `project` scopes (`gh auth refresh -s project`)
- **Forgejo / Gitea:** `FORGEJO_TOKEN` or `GITEA_TOKEN` environment variable (status lives in `status/` labels)
- **Optional:** [graphify](https://pypi.org/project/graphifyy/) (`uv tool install graphifyy`)
