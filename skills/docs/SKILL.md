---
name: docs
description: Create or incrementally update compact, audience-tailored project documentation (developers, end users, or both) in Markdown and/or an available wiki.
---

# docs

Builds or updates compact, understandable, straight-to-the-point project documentation in repo Markdown (`docs/`, `README.md`) and/or an available wiki (Outline, Notion, Confluence, GitHub Wiki, Forgejo/Gitea Wiki).

Read `../../CONVENTIONS.md` and `../../references/models.md` first (`<root>` is the directory containing them). Present all choices via the harness's interactive question dialog with concrete options and `(Recommended)` first.

## Steps

1. **Load context & config**:
   - Run `python <root>/cli/vf.py config`. Read `docs_mode` (default `markdown`), `docs_dir` (default `docs`), `docs_wiki` (default `auto`), `docs_wiki_target` (default `none`), `docs_language` (fallback: `kanban_language`), and `context` (e.g. `docs/app-context.md`).
   - Run `python <root>/cli/vf.py docs-check` (0 tokens) to see the last documented commit SHA and whether doc-relevant changes occurred since then.
2. **Choose audience (always ask interactively)**:
   Ask the user via the harness's interactive question dialog:
   - `Both — developers & end users (Recommended)`
   - `Developers only (architecture, setup, API/CLI, operations)`
   - `End users only (quickstart, workflows, features, FAQ)`
3. **Choose scope** (if documentation already exists; otherwise start with initial build):
   Ask interactively:
   - `Incremental update since last documented state (Recommended)` — uses `git diff <last_sha>..HEAD` from `vf docs-check`
   - `Full rebuild / audit` — reviews and refreshes the full doc structure
   - `Sync repo Markdown to wiki only` — offer only when `docs_mode` is `sync`
4. **Resolve output target & detect wiki** (when `docs_mode` is `wiki`, `sync`, or `split`):
   - If `docs_wiki` is `auto`, detect available wiki integrations in this order:
     1. **MCP wiki servers** available in the current harness (e.g. Outline, Notion, Confluence).
     2. **Forge wiki** (`github-wiki` via `<repo>.wiki.git` if `forge: github`, or `forgejo-wiki` if `forge: forgejo|gitea`).
     3. **Fallback**: if no wiki tool or remote wiki is available, inform the user and offer to fall back to local Markdown (`docs_dir`).
   - If `docs_wiki_target` is unset or `none`, list available collections/spaces/pages (or ask for the target space/title) via the interactive question dialog and offer to save `docs_wiki` and `docs_wiki_target` to `.vibe-flow.yml`.
5. **Select model & run `roles/documenter.md`**:
   - Follow `../../references/models.md` mandatory model discovery and pass `--model` + effort explicitly:
     - Incremental update or wiki sync -> `fast` (`minimal`/`low` effort).
     - Initial documentation or full rebuild -> `standard` (`medium` effort).
     - Never use `strong` or `frontier` for documentation.
   - Spawn `roles/documenter.md` (or run sequentially in single-agent mode) with: audience, scope, `docs_mode`, `docs_dir`, `docs_language`, resolved wiki target, `vf docs-check` output, and `docs/app-context.md`.
6. **Mark documented state & finish**:
   - Run `python <root>/cli/vf.py docs-check --mark` to record the current `HEAD` SHA as the last documented commit (stored in git-dir, leaving the working tree clean).
   - Print a concise summary of updated files and/or wiki URLs plus `Models` used.
   - If repo files changed (`markdown`, `sync`, or `split`), ask via the interactive question dialog whether to commit (`docs: update documentation`, in `commit_language`) and push.
