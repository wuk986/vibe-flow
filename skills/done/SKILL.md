---
name: done
description: Finish an issue after the user's manual check passed - squash-merge the PR, close the issue, move to Done, clean up worktree.
---

# done

The user runs this after their manual check passed; invoking it is their explicit approval to squash-merge.

## Steps

1. **Load context**: read `../../CONVENTIONS.md`, run `python <root>/cli/vf.py config`, read `../../forges/<forge>.md`.
2. **Pick the issue**: use the given number, else parse `<n>-<slug>` from the current branch, else list `Review` issues (`vf board list --status Review`) and let the user pick via the harness's interactive question dialog (`CONVENTIONS.md`). Run all following steps from the main checkout (first entry of `git worktree list`).
3. **Check**: verify the issue is in `Review`, has an open mergeable PR, and checks pass via `python <root>/cli/vf.py wait-checks --pr <pr>`. If checks fail, stay pending after timeout, or PR is not mergeable -> stop and report.
4. **Squash-merge**: squash-merge the PR with commit message `#<n>: <issue title>` (in Commit language) and delete the remote branch (adapter: Squash-merge).
5. **Close**: tick all `- [ ]` acceptance criteria in the issue body (except any moved to another issue), post a closing comment (manual check passed, merged as `<short sha>`), close the issue if the merge did not, and set status to `Done` (`vf board status`).
6. **Local cleanup**:
   1. Remove `<wt>` with `git worktree remove <wt>` (if dirty, stop and show changes; merge and board are already done). Remove `../<repo>.worktrees` if empty.
   2. `git fetch --prune` and `git branch -D <n>-<slug>` (required after squash-merge).
   3. If the main checkout is on the default branch, `git pull --ff-only` (if an untracked *Asset* blocks the pull, ask before removing if byte-identical; stop if different).
   4. If `graphify-out/` exists (or `graphify` != `off`), run `python <root>/cli/vf.py graph update`.
7. **Doc-update hint (0 tokens)**: run `python <root>/cli/vf.py docs-check --commit <merge-sha>`.
   - If `Docs-Update: NONE`: skip silently (0 extra tokens).
   - If `Docs-Update: RECOMMENDED (<reason>)`: ask via the harness's interactive question dialog whether to update docs now (`Later (Recommended)` / `Update now with /docs`).
8. **Report** the merge commit and issue URL in 1–2 lines.
