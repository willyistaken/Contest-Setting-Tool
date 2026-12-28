# Updating from the template

A repository created with **Use this template** shares no Git history with the
upstream template, so do not merge upstream into it. Instead,
`system/scripts/update_template.sh` applies the upstream tooling diff between two
commits to a new review branch.

## Update tooling

You need two full commit SHAs from upstream:

- **OLD**: the commit you last updated to, recorded on `main`:
  `git log main --grep='^Template-Upstream:' -1`. Before your first update, it is
  the upstream commit with the same tree as your initial commit:

  ```sh
  git fetch <UPSTREAM_URL> main
  git log FETCH_HEAD --format='%H %T' |
      grep " $(git rev-parse "$(git rev-list --max-parents=0 main)^{tree}")$"
  ```

- **NEW**: the reviewed upstream commit you want.

With no uncommitted changes and an up-to-date local `main`:
```sh
system/scripts/update_template.sh <UPSTREAM_URL_OR_REMOTE> <OLD> <NEW>
```

This stages the changes on `update/template-<NEW prefix>` without committing or
pushing. It covers `.github/`, `system/`, `docs/`, `templates/`, `examples/` and
`.gitignore`. `CODEOWNERS`, `.env` files, certificates and keys, `problems/`,
`assets/` and `contest.yaml` are never touched.

Local edits are kept by a three-way apply. Resolve any reported conflicts, then
`git add` the files. Review `git diff --cached`, including new workflow files:
they must name your `OWNER/REPO`, not the template's. Commit with the
`Template-Upstream: <NEW>` trailer the script prints, push, and open a pull
request to `main`, keeping the trailer in the merge commit message. If the
`Dockerfile` changed, rebuild images after merging.

## Propagate `main` to existing branches

Update the contest branch first, using a real merge commit (by pull request from
`main` if the branch is protected). Squash, rebase and cherry-pick break the
ancestry that CI's scope check relies on.

```sh
git fetch origin
git switch contest/<name> && git pull --ff-only
git merge --no-ff origin/main && git push
```

Only after that, update its problem branches:

```sh
git switch problem/<code> && git pull --ff-only
git merge origin/main && git push
```

Do not merge the contest branch into a problem branch.

## Local TMT for problem setters

Use the [TMT](https://github.com/Task-Management-Tools/tmt-cli) commit pinned by
`ARG TMT_REV` in `system/docker/Dockerfile`. You need Git, Python 3, PyYAML, your
problem's compilers, and `~/.local/bin` on `PATH`.

Install once:
```sh
git clone https://github.com/Task-Management-Tools/tmt-cli.git ~/.local/share/tmt-cli
mkdir -p ~/.local/bin
printf '#!/bin/sh\nexec python3 "$HOME/.local/share/tmt-cli/tmt.py" "$@"\n' >~/.local/bin/tmt
chmod +x ~/.local/bin/tmt
```

After installing, and whenever the pin changes, run from the repository root:
```sh
TMT_REV=$(sed -n 's/^ARG TMT_REV=//p' system/docker/Dockerfile)
git -C ~/.local/share/tmt-cli fetch origin
git -C ~/.local/share/tmt-cli checkout --detach "$TMT_REV"
tmt --help
```

If the pin changed, also rebuild the image used by `check_problem.sh`:
```sh
docker build --target build -t cst-build:local -f system/docker/Dockerfile .
```
