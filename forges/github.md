# GitHub adapter

Everything runs through `gh` and `python <root>/cli/vf.py` inside the project checkout. Requires `gh` with `repo` and `project` scopes (`gh auth refresh -s project`).

`<P>` is the project number from `.vibe-flow.yml` (`board`). `vf` stands for `python "<root>/cli/vf.py"`.

| Operation | Command |
|---|---|
| Set up board | `vf board init --title "<repo name>"` -> prints `<P>` (safe to re-run) |
| Set status | `vf board status --project <P> --issue <n> --status "<Status>"` |
| List issues in a status | `vf board list --project <P> --status "<Status>"` (or `--all` for all statuses in one call) |
| Remove from board | `vf board remove --project <P> --issue <n>` (leaves the issue open/closed as is) |
| Create issue | `gh issue create --title "<title>" --body-file <file> --label <type> --label risk/<class> [--label area/<x>] [--milestone "<name>"]` |
| Find duplicates | `gh issue list --state open --search "<keywords>"` |
| List issues | `gh issue list --state all --limit 1000 --json number,title,state,labels,createdAt,closedAt` |
| Read issue | `gh issue view <n> --json title,body,state,labels,comments,createdAt,closedAt` |
| Comment | `gh issue comment <n> --body-file <file>` |
| Edit issue body | `gh issue edit <n> --body-file <file>` |
| List labels | `gh label list --limit 200` |
| Set risk label | `gh issue edit <n> --remove-label risk/<old> --add-label risk/<new>` (omit `--remove-label` if none) |
| Create label | `gh label create "<name>" --color <hex> --description "<text>" --force` |
| List milestones | `gh api "repos/{owner}/{repo}/milestones?state=open" -q '.[].title'` |
| Create milestone | `gh api repos/{owner}/{repo}/milestones -f title="<name>"` |
| Create repo | `gh repo create <name> --private --source . --push` |
| List open PRs | `gh pr list --state open --limit 200 --json number,title,headRefName,body` |
| Find PR of branch | `gh pr view <branch> --json number,url,state,mergeable,statusCheckRollup` |
| Wait PR checks | `vf wait-checks --forge github --pr <pr>` -> prints `PASSED`, `FAILED`, `PENDING`, or `NO_CI` plus `Mergeable:` |
| Create PR | `gh pr create --head <branch> --title "<title>" --body-file <file>` |
| Squash-merge | `gh pr merge <pr> --squash --subject "<commit message>"`, then `git push origin --delete <branch>` (no `--delete-branch`, because the local branch is checked out in the worktree) |
| Close issue | `gh issue close <n>` |
