# GitHub checks and testing runner

The `lint`, `contest`, `problem-pr`, and `infra` jobs validate pull requests on
GitHub-hosted Ubuntu runners. Pull requests never import into CMS. The problem
workflow builds `cst-build:local` from the trusted `main` Dockerfile and invokes
`main`'s `system/scripts/check_problem.sh ABSOLUTE_PROBLEM_DIR`. Verification runs
inside Docker. Infra checks validate both Compose profiles and build the build
stage; they do not start CMS or alter a database.

## Branch rules

- Tooling changes use a normal feature branch and merge into `main`. They cannot
  change `problems/**`, `assets/**`, or `contest.yaml`.
- `problem/<code>` may change only `problems/<code>/**`. Pushes to these branches
  automatically import that problem into testing after a hosted policy check.
- `contest/<name>` may change `contest.yaml`, `problems/**`, and `assets/**`, including
  merging problem branches. The YAML `name` must equal the branch suffix.
- Names and codes use lowercase letters, digits, underscores, and hyphens, starting
  with a letter or digit. `contest.yaml` contains a `name` string and an ordered
  `problems` list of code strings. The full manifest schema (description, timezone,
  start/stop, languages, and ranking options) uses the trusted contest parser.
  The manifest is required on contest branches; tooling and problem branches may
  omit it outside contest PRs. Duplicate entries and missing problem directories
  or `problem.yaml` files fail validation. Existing unlisted problems produce warnings.
  Symlinks in problem trees are rejected before verification or import.

Problem branches should start from current `main`. Problem PRs target contest
branches; problem and contest branches cannot merge into tooling `main`. PR checks
validate the merged tree, including the target contest manifest. Policy checks compare the head
against its merge base with the PR base or `main`, including deleted paths and both
sides of renames. A deleted problem is not imported; deleting a directory does not
remove an existing testing task. Contest branches validate all changed problems in
the PR but do not deploy them automatically.

## Protect main before enabling deployment

Set `main` as the default branch. Require pull requests, maintainer review, code-owner
approval, dismissal of stale approvals, and the four hosted checks (`lint`, `contest`,
`problem-pr`, and `infra`). Select the actual job checks shown by GitHub after their first
run. Require branches to be up to date, block force pushes and deletion, and prevent
bypasses. Update `.github/CODEOWNERS` from `@willyistaken` to real maintainers with
write access; workflow and system changes need their review.

Protect `main` tags against creation too: the reusable call uses `@main`, so do not
allow a tag named `main` to shadow the protected branch. Restrict Actions permissions
to read-only contents by default. No workflow uses `pull_request_target` or inherits
secrets. Keep problem and contest branches writable only by trusted setters; fork
pull requests receive hosted validation only.

The first installation must land the CI scripts and reusable workflow on `main`
before ordinary PR checks can use them. Bootstrap this with maintainer review while
the self-hosted runner is offline, then enable required checks and runner access.
The protected `main` branch is the source of the checker, importer, and CI policy;
a PR that changes these files tests their syntax but begins using them for problem
verification only after those changes land on `main`.

## Isolated testing runner

Deployment requires an organization runner group supporting **selected workflow**
access. A runner label or selected-repository restriction alone is insufficient:
a writable branch could otherwise submit arbitrary host commands to the runner.
If that group restriction is unavailable, leave automatic deployment disabled and
run the importer manually in an isolated testing environment.

1. Move/adopt this repository in the intended organization. Change the explicit
   repository in `.github/workflows/problem-push.yml` and the repository guard in
   `problem-testing.yml` to its full `OWNER/REPO` name.
2. Create group `cst-testing`. Grant repository access only to this repository and
   workflow access only to
   `OWNER/REPO/.github/workflows/problem-testing.yml@refs/heads/main`.
   Do not allow this workflow from any problem branch or allow other workflows.
   GitHub documents the full-ref group restriction in
   [Managing access to self-hosted runners using groups](https://docs.github.com/en/actions/how-tos/manage-runners/self-hosted-runners/manage-access).
3. Provision `/var/lock/cst-testing-import.lock` as a regular file writable by
   every testing runner account on the host; keep it outside job workspaces.
   Install `flock` (util-linux). All runners sharing testing CMS must share this
   host and lock file. Register a Linux runner in that group with label
   `cst-testing`. Prefer a fresh,
   ephemeral VM per job and erase its workspace and Docker build containers after
   use. Give it Docker, Compose v2, Python 3 with PyYAML, Bash, Git, and a prebuilt
   `cst-build:local` image. Build the image from reviewed `main`:

   ```sh
   docker build -t cst-build:local --target build -f system/docker/Dockerfile .
   ```

4. Provision the testing CMS Compose service expected by `import_problem.sh` and
   configure it from reviewed `main`. The importer runs Docker internally; the
   workflow calls it with just the absolute problem directory. Testing must use a
   separate Docker daemon/host, database, volumes, and network from production.
   Do not mount a production Docker socket or production files into this runner.
   The runner must have no production credentials, SSH keys, database access,
   cloud metadata credentials, or network route to production. Docker access is
   host access; problem generators and solutions are executable, untrusted input.
5. Keep testing Compose configuration available to the trusted checkout without
   copying anything from the problem branch. Use an operator-controlled external
   environment configuration (for example the runner service environment or
   Compose `COMPOSE_ENV_FILES`) for testing settings. Confirm the existing
   `testing` service is reachable with the trusted Compose project before enabling
   pushes. Do not place credentials in the Git checkout or action inputs.

Only `problem-testing.yml` from protected `main` can schedule the self-hosted job.
It accepts no workflow inputs or secrets, requires a same-repository problem-branch
push, validates branch scope first on a hosted runner, then revalidates on the
isolated runner. The checkouts disable credential persistence. Host Python and
shell scripts come from the separate trusted `main` checkout; branch files supply
only the problem tree. Arguments use environment variables and Python argument
arrays, so branch names and paths are never inserted into shell source. The
unprivileged hosted checks and isolated runner still execute problem code in
Docker; container isolation does not make a shared production host appropriate.

Testing imports use per-branch concurrency and a shared host `flock`, and are
never cancelled mid-import. New pending pushes may replace older pending pushes
on the same branch; pushes for different problems do not replace one another.
A new push imports
the current problem into testing with the importer's existing idempotency behavior.
No workflow deploys production or triggers a contest deployment. Keep any production
import a separate operator action using reviewed contest content.

## Smoke check

After the hosted checks pass on the initial installation, push a minimal change to
`problem/<code>` in a disposable testing installation. Confirm the hosted scope
check completes, the reusable workflow identity resolves to `main`, and only the
matching testing task changes. A PR should run all four hosted checks without
scheduling a self-hosted job. A problem branch changing `.github/**` must fail scope
validation, and a workflow attempting to use `cst-testing` outside the allowed
reusable workflow must be denied by GitHub's runner-group policy.
