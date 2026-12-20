# vibe-flow rules

Add this short block to your project's `AGENTS.md` (and `@AGENTS.md` in `CLAUDE.md` if you also use Claude Code):

- **Board**: only the `issue`, `work`, `done`, and `review` skills change issues, statuses, and PRs; `review` never changes code. Status `Review` is reached only through `work` after gate and review pass. Ask before any other board change.
- **User files**: ask before deleting or moving files the user placed in the project, even when committed.
- **Principles**: follow `PRINCIPLES.md` for every code change.
