# Forgejo and Gitea adapter

Serves both Forgejo and Gitea via REST API (`gitea.md` points here). Status lives purely in `status/` labels (`status/backlog`, `status/in-progress`, `status/review`) and closed state (`Done`). No browser/UI board sync is used.

## Auth & CLI

The token comes from `FORGEJO_TOKEN` (Forgejo) or `GITEA_TOKEN` (Gitea). Never print it. `<host>`, `<owner>`, `<repo>` come from `git remote get-url origin`. `vf` stands for `python "<root>/cli/vf.py"`.

```bash
curl -sS -H "Authorization: token $<TOKEN>" -H "Content-Type: application/json" \
  "https://<host>/api/v1/repos/<owner>/<repo>/<path>" [-X <METHOD> -d @<json file>]
```

| Operation | Command / Request (`<path>` relative to repo) |
|---|---|
| Check access | `GET https://<host>/api/v1/user` |
| Set up board | Create the `status/` labels (via `setup`); store `board: none` in `.vibe-flow.yml` |
| Set status | `vf board status --forge <forge> --issue <n> --status "<Status>"` |
| List issues in a status | `vf board list --forge <forge> --status "<Status>"` (or `--all`) |
| Remove from board | `vf board remove --forge <forge> --issue <n>` |
| Create issue | `POST issues` `{"title", "body", "labels": [<ids>], "milestone": <id>}` |
| Find duplicates | `GET issues?state=open&type=issues&q=<keywords>` |
| Read issue | `GET issues/<n>` and `GET issues/<n>/comments` |
| List issues | `GET issues?state=all&type=issues&limit=50&page=<p>` until `< 50` items |
| Comment | `POST issues/<n>/comments` `{"body"}` |
| Edit issue body | `PATCH issues/<n>` `{"body"}` |
| List labels | `GET labels?limit=100` |
| Create label | `POST labels` `{"name", "color": "#rrggbb", "description"}` |
| Update label | `PATCH labels/<id>` `{"description"}` |
| Set risk label | `DELETE` old `risk/` label ID, then `POST issues/<n>/labels` with new ID |
| List milestones | `GET milestones?state=open` |
| Create milestone | `POST milestones` `{"title"}` |
| Create repo | `POST https://<host>/api/v1/user/repos` `{"name", "private": true}`, add remote, push |
| List open PRs | `GET pulls?state=open&limit=50` |
| Find PR of branch | `GET pulls?state=open`, match `head.ref` |
| Wait PR checks | `vf wait-checks --forge <forge> --pr <index>` -> prints `PASSED`, `FAILED`, `PENDING`, or `NO_CI` plus `Mergeable:` |
| Create PR | `POST pulls` `{"head": "<branch>", "base": "<default>", "title", "body"}` |
| Squash-merge | `POST pulls/<index>/merge` `{"Do": "squash", "MergeTitleField": "<commit message>", "delete_branch_after_merge": true}` |
| Close issue | `PATCH issues/<n>` `{"state": "closed"}` |
