---
name: setup
description: Set up the current project for the vibe-flow kanban workflow (.vibe-flow.yml, AGENTS.md rules, board, labels, test/lint commands, optional graphify).
---

# setup

Prepares any project for `issue`, `work`, `done`, and `review`. Re-running updates the existing setup in place.

Read `../../CONVENTIONS.md` first (`<root>` is the directory containing it). Present all questions and choices via the harness's interactive question dialog with concrete options and `(Recommended)` first (see *User interaction & guided questions* in `CONVENTIONS.md`).

## Steps

1. **Repository**: verify this is a git repo with an `origin` remote. Without one, ask for the forge and offer to create a private repo (adapter: Create repo).
2. **Forge**: `github.com` in `origin` -> `github`. Any other host -> check `https://<host>/api/v1/version` (`+gitea-` -> `forgejo`, plain version -> `gitea`; confirm with the user). Read `../../forges/<forge>.md` and verify access (`gh auth status` or Forgejo/Gitea Check access).
3. **Languages**: ask for **Kanban language** and **Commit language** (on re-run, show existing values and keep unless changed).
4. **Test and lint**: detect commands from project files (`package.json`, `pyproject.toml`, `Makefile`, CI config) and run each once. Show commands and results for user confirmation.
   - No test setup -> propose the minimal standard framework for the language with one smoke test; set up after user OK.
   - No linter -> ask whether to add one or record `none`.
5. **Board**:
   - GitHub: run `python <root>/cli/vf.py board init --title "<repo name>"` and store the printed project number.
   - Forgejo/Gitea: store `board: none` (status lives in `status/` labels).
6. **Labels**: create the labels from `CONVENTIONS.md` (`status/` on Forgejo/Gitea only) with their descriptions, keeping existing colors. Propose 3–6 `area/` labels from the codebase structure and create what the user confirms.
7. **App context**: check if an architecture/big-picture doc exists (e.g. `docs/app-context.md`). If missing, create `docs/app-context.md` from `../../references/app-context-template.md` filled from the codebase and user input (including `Shared Building Blocks`, keep it <= 80 lines).
8. **Documentation (optional)**: run `python <root>/cli/vf.py wiki status` to check if the repo's Forge wiki (`<origin>.wiki.git`) is active. Ask via the interactive question dialog for `docs_mode` (`sync (Recommended)` if wiki is available, else `markdown (Recommended)`, plus `wiki` and `split`) and `docs_language` (default: `kanban_language`).
9. **graphify (mandatory decision — never skip silently)**:
   - Add `graphify-out/` to `.gitignore` so generated files never dirty a worktree.
   - If `graphify` is not yet set in `.vibe-flow.yml` (or is not `off` while `graphify-out/graph.json` is missing), **always ask** via the interactive question dialog:
     - `Enable graphify & build initial graph now (Recommended)` -> install if missing (`uv tool install graphifyy`), run `python <root>/cli/vf.py graph update`, verify `AVAILABLE` with node/edge count, and record `graphify: auto` (or `required`).
     - `Disable graphify for this repo (graphify: off)` -> record `graphify: off` explicitly so later runs do not nag.
   - Never leave `graphify` unset or skip the question.
10. **Config & rules**:
   - Write `.vibe-flow.yml` with `forge`, `board`, `context`, `test`, `lint`, `max_file_lines: auto`, `dupe_min_lines: 8`, `security_audit` (auto-detect e.g. `npm audit --audit-level=high`, `cargo audit`, `pip-audit`, `dotnet list package --vulnerable`, or `none`), `serial_gate` (`true` if tests use a shared port/DB), `docs_mode`, `docs_dir: docs`, `docs_wiki: auto`, `docs_wiki_target: none`, `docs_language`, `graphify`, `kanban_language`, `commit_language`.
   - Ensure `AGENTS.md` contains the short `## vibe-flow` rule block (board discipline, user files, `PRINCIPLES.md`). If `CLAUDE.md` exists and does not reference `AGENTS.md`, offer to add `@AGENTS.md`.
11. **Summary checklist & Commit**: show a compact setup summary (`Forge`, `Board`, `Test`, `Lint`, `Docs`, `Graphify: active (<nodes> nodes) | off`) and ask via the interactive question dialog whether to commit (`chore: set up vibe-flow`, in Commit language) and push.
