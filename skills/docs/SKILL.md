---
name: docs
description: Create or incrementally update compact, audience-tailored project documentation (developers, end users, or both) in repo Markdown and/or the repo's Forge wiki (GitHub, Forgejo, Gitea).
---

# docs

Builds or updates compact, understandable, straight-to-the-point project documentation in repo Markdown (`docs/`, `README.md`) and/or the repository's Forge wiki (**GitHub Wiki**, **Forgejo Wiki**, or **Gitea Wiki**) **strictly via local CLI (`python <root>/cli/vf.py wiki ...` and `git`) — never via browser/cloud extensions or external wiki plugins**.

Read `../../CONVENTIONS.md` and `../../references/models.md` first (`<root>` is the directory containing them). Present all choices via the harness's interactive question dialog with concrete options and `(Recommended)` first.

## Steps

1. **Load context, config & wiki status (0 tokens)**:
   - Run `python <root>/cli/vf.py config`. Read `docs_mode`, `docs_dir` (default `docs`), `docs_wiki` (default `auto`), `docs_wiki_target` (default `none`), `docs_language` (fallback: `kanban_language`), and `context` (e.g. `docs/app-context.md`).
   - Run `python <root>/cli/vf.py docs-check` to inspect the last documented commit SHA and whether doc-relevant changes occurred since then.
   - Run `python <root>/cli/vf.py wiki status` to check whether the repository's Forge wiki (`<origin>.wiki.git`) is available.
2. **Resolve `docs_mode` (never silently skip the wiki)**:
   - If `docs_mode` is **not set** in `.vibe-flow.yml`, ask the user interactively:
     - When `WIKI: AVAILABLE`: `Sync — Repo Markdown + Forge Wiki (Recommended)` | `Repo Markdown only` | `Forge Wiki only` | `Split — Dev in Repo, User in Forge Wiki`
     - When `WIKI: UNAVAILABLE`: `Repo Markdown only (Recommended)` | `Sync — Repo Markdown + Forge Wiki (enable wiki in repo settings first)`
     - Offer to save the chosen `docs_mode` to `.vibe-flow.yml`.
   - If `docs_mode` is `wiki`, `sync`, or `split` and `WIKI: UNAVAILABLE`, stop and tell the user clearly how to enable/initialize the Forge wiki (enable Wiki in repo settings and create the initial `Home` page once), or ask whether to run `markdown` only for this run.
3. **Choose audience (always ask interactively)**:
   Ask the user via the harness's interactive question dialog:
   - `Both — developers & end users (Recommended)`
   - `Developers only (architecture, setup, API/CLI, operations)`
   - `End users only (quickstart, workflows, features, FAQ)`
4. **Choose scope** (if documentation already exists; otherwise start with initial build):
   Ask interactively:
   - `Incremental update since last documented state (Recommended)` — uses `git diff <last_sha>..HEAD` from `vf docs-check`
   - `Full rebuild / audit` — reviews and refreshes the full doc structure
   - `Sync repo Markdown to Forge wiki only` — offer when `docs_mode` is `sync` (runs `vf wiki sync` directly at 0 LLM tokens)
5. **Select model & run `roles/documenter.md`**:
   - Follow `../../references/models.md` mandatory model discovery and pass `--model` + effort explicitly:
     - Incremental update -> `fast` (`minimal`/`low` effort).
     - Initial documentation or full rebuild -> `standard` (`medium` effort).
     - Never use `strong` or `frontier` for documentation.
   - If `docs_mode` is `wiki` or `split`, run `python <root>/cli/vf.py wiki pull` first and pass the printed `WIKI_DIR` path to `roles/documenter.md` so it edits the wiki checkout inside `.git/vibe-flow-wiki` cleanly.
   - Spawn `roles/documenter.md` (or run sequentially in single-agent mode) with: audience, scope, `docs_mode`, `docs_dir`, `WIKI_DIR` (if applicable), `docs_language`, `vf docs-check` output, and `docs/app-context.md`.
6. **Mandatory Forge wiki sync / push (0 tokens — never skip when configured)**:
   - If `docs_mode` is `sync`: run `python <root>/cli/vf.py wiki sync --dir <docs_dir> --message "docs: sync wiki"` and verify `WIKI_SYNC: OK` (or `NO_CHANGES`).
   - If `docs_mode` is `wiki` or `split`: run `python <root>/cli/vf.py wiki push --message "docs: update wiki"` and verify `WIKI_PUSH: OK` (or `NO_CHANGES`).
   - If the wiki push fails (e.g. auth or permissions), report the exact error clearly — never claim the wiki was updated if `vf wiki` did not succeed.
7. **Mark documented state & finish**:
   - Run `python <root>/cli/vf.py docs-check --mark` to record the current `HEAD` SHA as the last documented commit (stored in git-dir, leaving the working tree clean).
   - Print a concise summary of updated repo files, synced/pushed wiki pages + `WIKI_URL`, and `Models` used.
   - If repo files changed (`markdown`, `sync`, or `split`), ask via the interactive question dialog whether to commit (`docs: update documentation`, in `commit_language`) and push.
