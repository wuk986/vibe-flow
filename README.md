# vibe-flow

A kanban-driven vibe coding workflow for **any harness and any model** — works with **Antigravity, Claude Code, Codex, Orca.dev, T3 Code, OpenCode, and Herdr**. The forge is the source of truth: issue, plan, work done, and manual test instructions live on GitHub, Forgejo, or Gitea.

```text
issue -> Backlog -> work -> In Progress -> Review -> (manual check) -> done -> Done
                               ^              |
                               └── work <n> <feedback>
```

| Skill | What it does |
|---|---|
| `setup` | Creates `.vibe-flow.yml`, adds the 3-line `AGENTS.md` rule block, sets up board/labels, detects test & lint, optional `graphify` |
| `issue <description>` | Duplicate check, analysis (fast path for small chores, `strong` planner otherwise), open questions, draft -> Backlog with `risk/` label |
| `work [#n] [feedback]` | Worktree + branch, plan/delta-check (or fast path), test-first build, deterministic `vf gate` & `vf scope`, risk-based review on filtered `vf diff`, PR, `vf wait-checks`, hand-over -> Review (`✅` / `⏳` / `❌`) |
| `done [#n]` | After manual check: squash-merge (`#<n>: <title>`), close issue, Done, remove worktree & branch |
| `review [#n \| topic]` | Single-pass `vf board-facts` + `vf gate`, parallel area audits, verification, review report, confirmed Backlog follow-ups |

## Install

### Agent-Skills harnesses (Antigravity, Codex, OpenCode, Orca.dev, T3 Code, Herdr)

```bash
git clone https://github.com/wuk986/vibe-flow.git
python vibe-flow/adapters/install.py --scope user      # ~/.agents/skills/vibe-flow-*
# or per project:
python vibe-flow/adapters/install.py --scope project   # ./.agents/skills/vibe-flow-*
```

### Claude Code

```bash
claude plugin marketplace add wuk986/vibe-flow
claude plugin install vibe-flow@vibe-flow
```

Then run `setup` once in each project.

## Zero-token deterministic CLI (`cli/vf.py`)

Mechanical checks never burn LLM tokens and run identically on Windows, macOS, and Linux (Python 3 stdlib only, zero dependencies):

- `vf config` — reads `.vibe-flow.yml` (with fallback to `AGENTS.md` / `CLAUDE.md`)
- `vf state` — persists per-worktree run state inside git-dir (clean `git status`, crash recovery & cross-harness handoff)
- `vf gate` — runs test + lint + language-aware file-size guard + security guard, extracts compact failures, caches `gate.ok` bound to `DIFF_HASH`
- `vf size` — checks changed code files against language-aware line limits (UI 300, compact/scripting 400, verbose/systems 500; configurable in `.vibe-flow.yml`)
- `vf security` — 0-token secret scanner (blocks leaked keys/`.env`), dangerous-pattern warnings (forwarded to reviewer), and optional `security_audit` when dependency manifests change
- `vf scope` — checks changed files against plan paths
- `vf diff` — produces reviewer diff excluding lockfiles, minified bundles, and binary assets
- `vf conflicts` — detects file overlaps with other active parallel worktrees before coding
- `vf graph` — runs `graphify query|path|explain` automatically locating `graphify-out/graph.json` in the main checkout from any worktree
- `vf wait-checks` — polls PR CI checks + mergeability in one process
- `vf board` / `vf board-facts` — optimized GitHub Projects v2 and Forgejo/Gitea REST operations (single-pass issue export for `review`, no browser UI sync)

Run CLI tests: `python -m unittest discover -s cli -v`

## Whole-app context, file-size limits & parallel agents

- **Big picture (`docs/app-context.md`):** a concise (<= 80 lines) living architecture & invariants doc read by every role (`planner`, `worker`, `reviewer`) and checked via the reviewer's mandatory `CONTEXT:` line, so individual issues never drift from the app as a whole.
- **Language-aware file-size limits (`vf gate` / `vf size`):** prevents unbounded file growth at 0 LLM tokens, with automatic exclusions for tests, migrations, and generated files:
  - **300 lines:** UI components (`.tsx`, `.jsx`, `.vue`, `.svelte`, `.astro`)
  - **400 lines:** compact/scripting languages & styles (`.py`, `.ts`, `.js`, `.go`, `.rb`, `.kt`, `.php`, `.sh`, `.css`, `.scss`, ...)
  - **500 lines:** statically typed / systems languages (`.rs`, `.cs`, `.java`, `.c`, `.cpp`, `.h`, `.swift`, `.dart`, `.scala`, `.zig`, `.xaml`)
  - **Two-stage + ratchet:** >=80% prints a soft warning; >100% fails `vf gate` (`RED`). Existing oversized files are grandfathered and only fail if they grow further. Configurable in `.vibe-flow.yml` (`max_file_lines: auto | <number> | none`, `max_file_lines_ext: rs=650, tsx=250`).
- **Parallel agents:** every issue runs in an isolated worktree with its own git-dir state (`vf state` / `gate.ok`), `vf conflicts` catches file overlaps early, and `serial_gate: true` queues test runs cleanly when tests share a port or local database.
- **Guided interactive questions:** all open questions, pickers, and confirmations use the harness's interactive question dialog (`ask_question` / `AskUserQuestion` / equivalent) with 2–4 concrete options and `(Recommended)` first.

## Model-agnostic capability tiers & dynamic discovery

Skills and roles never hardcode vendor models. Before spawning workers/subagents, the orchestrator discovers available models and effort levels in the active harness (or reads `~/.config/vibe-flow/models.yml`), maps the four abstract tiers (`fast`, `standard`, `strong`, `frontier`) to the most cost- and token-efficient available model, and always passes `--model` + effort explicitly. Includes a single-agent fallback in [references/models.md](references/models.md).

## Requirements

- **Python 3.9+** (stdlib only) and **Git**
- **GitHub:** `gh` CLI with `repo` and `project` scopes (`gh auth refresh -s project`)
- **Forgejo / Gitea:** `FORGEJO_TOKEN` or `GITEA_TOKEN` environment variable (status lives in `status/` labels)
- **Optional:** [graphify](https://pypi.org/project/graphifyy/) (`uv tool install graphifyy`)
