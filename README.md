# Contest Setting Tool

A single-host GitHub template for setting problems with [TMT](https://github.com/Task-Management-Tools/tmt-cli)
and judging them with [CMS](https://github.com/cms-dev/cms). Setters use Git and
TMT. Administrators use Docker Compose and Bash scripts.

| Branch | Purpose | Deployment |
| --- | --- | --- |
| `main` | Reviewed infrastructure, examples and workflows | None |
| `problem/graph` | Changes under `problems/graph/` only | Successful pushes update testing |
| `contest/final` | Selected problem revisions, assets and `contest.yaml` | Manual import or update only |

PRs validate changes. A problem can be merged into several contest branches.
Testing and production use separate PostgreSQL databases, so both can have
a task called `graph`. Official contests share a database and must have distinct
task codes. The importer rejects conflicts.

## Try it on one Linux machine

Use rootful Docker Engine, Compose v2 or later, Bash and Git. The tested host
uses x86-64 Linux and cgroup v2. Use a dedicated judge machine. Each CMS service
runs privileged for isolate, with a private cgroup namespace. Do not apply
the legacy cgroup v1 GRUB settings. No host Python or compiler is needed for
the administration scripts.

From the repository root, build the disposable TMT image and the CMS image.
Copy the environment file once and set separate random database and administrator
passwords for the environments you intend to run. Keep it outside Git.

```bash
cp -n system/.env.example system/.env
chmod 600 system/.env
# Edit system/.env and set TESTING_PASSWORD and TESTING_ADMIN_PASSWORD.
docker build --target build -t cst-build:local system/docker
docker build -t cst-cms:local system/docker
docker compose -f system/compose.yaml --profile testing up -d --no-build --wait
system/tests/check_sandbox.sh
system/scripts/import_problem.sh examples/aplusb
```

Visit [testing](http://localhost:8080/), [admin](http://localhost:8080/admin/)
or [ranking](http://localhost:8080/ranking/testing/). The initial administrator
is `admin`. On an existing database, changing the environment file does not
reset accounts. The sandbox check deliberately exceeds a 24 MiB limit and
reports success only if isolate observes the cgroup kill.

The default bind address is loopback. Set free host ports in `system/.env` if
80, 443, 8080 or 8081 are occupied. See [nginx and TLS](docs/nginx.md) before
exposing the service. Keep admin access on a trusted network.

## Set a problem

Follow the [pinned TMT setup](docs/updates.md) and [problem conventions](docs/problems.md).
For a first problem, copy the example under the same code.

```bash
git switch -c problem/aplusb main
mkdir -p problems
cp -R examples/aplusb problems/
cd problems/aplusb
tmt gen --verify-hash
tmt verify
git add .
git commit -m "Add aplusb"
git push -u origin problem/aplusb
```

Configure the [GitHub checks, CODEOWNERS and restricted runner](docs/github.md)
before allowing setter pushes. Replace the repository identity in both testing
workflows when adopting the template. Never give a setter-controlled workflow
access to a privileged runner. For a shared host without runner isolation,
leave the runner offline and use the manual testing import shown above.

## Run an official contest

Start from `main`, create `contest/final`, copy `templates/contest.yaml` to
`contest.yaml`, set `name: final`, and commit it. Merge problem branches by PR.
List the chosen codes under `problems` in display order. Leave reserves unlisted.
Set `ranking.enabled` to enable a separate scoreboard at `/ranking/final/`.

On the judge host, use a reviewed checkout of that branch. Build both images
as above, then set `PRODUCTION_PASSWORD` and `PRODUCTION_ADMIN_PASSWORD`.
Production works independently of testing and GitHub Actions.

```bash
docker compose -f system/compose.yaml --profile production up -d --no-build --wait
system/scripts/check_contest.sh
system/scripts/import_contest.sh
# After reviewing a later revision
system/scripts/update_contest.sh
system/scripts/update_contest.sh --task aplusb
```

Open [official CMS](http://localhost:8081/). Updates skip identical packages,
stage new datasets during a contest and require confirmation after it ends.
Deleting a task is a separate destructive operation. See the
[contest guide](docs/contest.md) for timing, removal and manual verification.

To rehearse all six languages, import the example with
`languages: [C++23, C, Python3, Java, Rust, Haskell]`, create a hidden
participant named `check` in the admin UI, and run
`system/scripts/verify_contest.sh --cms check system/tests`. This submits
real solutions to the active dataset and checks their scores.

## Operations

Use both `--profile testing --profile production` flags to start both environments.
To release testing resources while keeping production online, run
`docker compose -f system/compose.yaml stop testing testing-db`. Named volumes
hold the PostgreSQL databases and CMS state. Back them up before upgrades.
Never use `down -v` on a contest you need to keep.

The [Dockerfile](system/docker/Dockerfile) pins TMT, CMS development and isolate
revisions. Ubuntu 26.10 packages supply the toolchains. The image adds GNU++23
to CMS, enables the GHC runtime thread, and shortens scoreboard reconciliation
to ten seconds. A toolchain upgrade requires a fresh rehearsal. Machine
distribution and participant provisioning are outside this prototype.
