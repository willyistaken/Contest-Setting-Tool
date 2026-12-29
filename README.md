# Contest Setting Tool

GitHub template for setting problems with [TMT](https://github.com/Task-Management-Tools/tmt-cli)
and judging them with [CMS](https://github.com/cms-dev/cms).

Details are in the [wiki](https://github.com/willyistaken/Contest-Setting-Tool/wiki).
Repositories created from this template do not get a copy of the wiki, so read
it there.

Judge and testing machines need x86-64 Linux with cgroup v2, rootful Docker,
Compose v2, Bash and Git.

## 1. Create your repository

1. Click **Use this template** → **Create a new repository**.
2. Make it **private**: it holds unreleased problems. Branch protection on a
   private repository needs a paid plan (GitHub Team for organizations).

## 2. GitHub settings

Details: [GitHub and testing runner](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#repository-settings)

1. Replace `@willyistaken` in `.github/CODEOWNERS` with your maintainers team.
2. Open a first pull request so the checks run once and can be selected.
3. Branch protection on `main`: pull request with 1 approval, code-owner review,
   required checks `lint`, `contest`, `problem-pr`, `infra`.
4. Branch ruleset on `contest/**`: pull request with 0 approvals, code-owner
   review, required checks `contest` and `problem-pr`, no force push or
   deletion, admin bypass.
5. Tag ruleset: block the tag `main`.
6. Settings → Actions → General: read-only workflow token; require approval for
   fork pull request workflows from external contributors.

## 3. Testing runner (optional)

Deploys problem pushes to a testing CMS. Without it, pushes deploy nothing.
Follow the full steps in
[Testing runner](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#testing-runner).
Do not register a runner before reading them.

1. Organization owner, once: move the repository to the organization; create the
   runner group `cst-testing` with access to this repository and selected
   workflow `ORG/REPO/.github/workflows/problem-testing.yml@refs/heads/main`.
2. Set `ORG/REPO` in the `uses:` line of `.github/workflows/problem-push.yml` and
   in `EXPECTED:` of `.github/workflows/problem-testing.yml`. Until both match,
   problem pushes fail with an error naming the repository.
3. Set up the testing host and register the runner.

## 4. Set a problem

Details: [Problem setting](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting)

Maintainer, once per contest (needs admin bypass):

```sh
git switch -c contest/final main
cp templates/contest.yaml contest.yaml
# Set "name: final" and the contest times.
git add contest.yaml
git commit -m "Create contest final"
git push -u origin contest/final
```

Setter, once: [install TMT](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting#local-tmt-for-problem-setters).

Setter, for each problem:

```sh
git switch main && git pull
git switch -c problem/graph
mkdir -p problems
cp -R examples/aplusb problems/graph
cd problems/graph
# Set "short_name: graph" in problem.yaml, then write the problem.
tmt gen
tmt verify
git add .
git commit -m "Add graph"
git push -u origin problem/graph
```

Then open a pull request from `problem/graph` into `contest/final`. It merges
once the checks pass. A maintainer then lists `graph` under `problems` in that
branch's `contest.yaml` (admin bypass; pull requests cannot change it).

Problem checks are capped at 8 GB memory, 4096 processes, 4 CPUs and 30 minutes.
A failure naming `CST_CHECK_*` means a cap was hit.

## 5. Run a contest on the judge machine

Details: [Contest operations](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Contest-operations),
[nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS),
[Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment)

1. Clone the contest branch and build the images.

   ```sh
   git clone -b contest/final <your-repo-url> contest
   cd contest
   docker build --target build -t cst-build:local system/docker
   docker build -t cst-cms:local system/docker
   ```

2. Configure. Set `PRODUCTION_PASSWORD` and `PRODUCTION_ADMIN_PASSWORD`, for
   example from `openssl rand -hex 32`.

   ```sh
   cp -n system/.env.example system/.env
   chmod 600 system/.env
   mkdir -p system/certs
   "${EDITOR:-nano}" system/.env
   ```

3. Start, check and import.

   ```sh
   docker compose -f system/compose.yaml --profile production up -d --no-build --wait
   system/scripts/check_contest.sh
   system/scripts/import_contest.sh
   ```

4. Open <http://localhost:8081/> (admin: <http://localhost:8081/admin/>, user
   `admin`). Read
   [exposure](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS#exposure)
   before opening it to other machines.

5. After reviewing a later revision, pull and update.

   ```sh
   git pull --ff-only
   system/scripts/update_contest.sh                 # everything
   system/scripts/update_contest.sh --task graph    # one task
   ```

No internet on the judge machine? Move the images with `docker save` and
`docker load`, and the repository with `git bundle`:
[Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment).

## 6. Update the template tooling

```sh
system/scripts/update_template.sh https://github.com/willyistaken/Contest-Setting-Tool <OLD_SHA> <NEW_SHA>
```

Details: [Updating the template](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Updating-the-template)
