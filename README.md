# Contest Setting Tool

A GitHub template for preparing programming contest problems with
[TMT](https://github.com/Task-Management-Tools/tmt-cli) and judging them with
[CMS](https://github.com/cms-dev/cms) in Docker.

## How it works

Problem setters write problems locally with TMT on `problem/<code>` branches and
open pull requests into a `contest/<name>` branch. Organisers keep scripts and
Docker tooling on `main`, maintain `contest.yaml` on `contest/<name>`, and can
optionally run a testing CMS that imports problem pushes automatically. On
contest day, the judge machine runs CMS from a plain `git clone` of
`contest/<name>` and needs no GitHub connection at runtime.

- `main` — tooling (scripts, Docker files, workflows). Setters do not change it.
- `problem/<code>` — one branch per problem; only `problems/<code>/` changes there.
- `contest/<name>` — one branch per contest; holds `contest.yaml` and merged problems.

Detailed documentation lives in the
[wiki](https://github.com/willyistaken/Contest-Setting-Tool/wiki). Repositories
created from this template do not get a copy of the wiki, so read it there.

## 1. Set up the repository (organiser)

### Create a private repository

1. Click **Use this template** → **Create a new repository**.
2. Set it to **Private** (it holds unreleased problems).
3. Add only **trusted** collaborators.

This guide assumes a free private repository with no branch protection, meaning
anyone with write access can push to any branch and run code on the testing
host. For optional hardening on paid plans or public repositories, see
[Repository settings](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#repository-settings).

### Point the repository at itself

Edit these files on `main`, then commit and push them:

1. In `.github/CODEOWNERS`, replace `@willyistaken` with your maintainers.
   (Without branch protection, this only requests their review.)
2. Replace `willyistaken/Contest-Setting-Tool` with your `OWNER/REPO` in both:
   - the `uses:` line of `.github/workflows/problem-push.yml`
   - `EXPECTED:` in `.github/workflows/problem-testing.yml`

   Until both match your repository, pushes to `problem/<code>` fail with an
   error naming the repository.

Then, in GitHub, open **Settings → Actions → General** and set the workflow
token to read-only.

### Create a contest branch (once per contest)

```sh
git switch -c contest/final main
cp templates/contest.yaml contest.yaml
# Edit contest.yaml: set "name: final", timezone, contest times, and languages.
git add contest.yaml
git commit -m "Create contest final"
git push -u origin contest/final
```

**Tip:** Make `contest/final` your default branch (**Settings → General →
Default branch**). New pull requests will then target the contest branch instead
of `main`, and fresh clones will check it out. Keep `main` as the tooling
branch, and still start new `problem/<code>` branches from `main`.

## 2. Write and add a problem (setter & organiser)

Details: [Problem setting](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting)

### Problem setter

Once, [install TMT](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting#local-tmt-for-problem-setters).

For each problem (use a lowercase code like `graph`):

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

Open a pull request from `problem/graph` into `contest/final` and merge it once
the checks pass.

### Organiser

Add `graph` under `problems` in `contest.yaml` and commit directly on
`contest/final`. CI rejects `contest.yaml` edits from any other branch.

> **Check limits:** Automated problem checks are capped at 8 GB memory, 4096
> processes, 4 CPUs, and 30 minutes. A failure naming `CST_CHECK_*` means one of
> those limits was hit.

## 3. Set up a testing CMS (optional, organiser)

Run a testing CMS on a separate Linux machine or VM (not your production judge
machine) so setters can try their problems in CMS before the contest.

Details: [Testing runner](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#testing-runner)

**Host requirements:** x86-64 Linux with cgroup v2, rootful Docker Engine,
Compose v2, Bash, and Git. (If you also set up the automatic runner below,
install `python3`, `python3-yaml`, and `flock` from `util-linux`.)

### Start the testing CMS

```sh
sudo git clone -b main <your-repo-url> /srv/cst
sudo chown -R "$USER" /srv/cst
cd /srv/cst
cp system/.env.example system/.env
chmod 600 system/.env
# Set TESTING_PASSWORD and TESTING_ADMIN_PASSWORD, e.g. from: openssl rand -hex 32
"${EDITOR:-nano}" system/.env
docker build --target build -t cst-build:local system/docker
docker build -t cst-cms:local system/docker
docker compose -f system/compose.yaml --profile testing up -d --no-build --wait
system/tests/check_sandbox.sh
system/scripts/import_problem.sh examples/aplusb
```

> **HTTPS (optional):** Only if you plan to enable HTTPS, run
> `mkdir -p system/certs` before the first `docker compose up` (otherwise Docker
> creates it owned by root), then follow
> [nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS).

First startup creates the `testing` contest automatically. Open:

- Contestant UI: <http://localhost:8080/>
- Admin UI: <http://localhost:8080/admin/> (user `admin`)
- Ranking: <http://localhost:8080/ranking/testing/>

To import a problem by hand, check out its branch anywhere and run:

```sh
/srv/cst/system/scripts/import_problem.sh <checkout>/problems/<code>
```

### Auto-import problem pushes (optional)

A self-hosted GitHub Actions runner on the testing host imports every push to a
`problem/<code>` branch automatically.
Without a runner, each problem push leaves an `import` job waiting in the
Actions tab until GitHub drops it; that is harmless.

1. Make sure `python3`, `python3-yaml`, and `flock` (`util-linux`) are
   installed. Create a dedicated user for the runner, add it to the `docker`
   group, and hand over `/srv/cst`:

   ```sh
   sudo chown -R <runner-user> /srv/cst
   ```

2. As that user, create the import lock file (kept across reboots):

   ```sh
   echo "f /run/lock/cst-testing-import.lock 0600 $USER $USER -" | sudo tee /etc/tmpfiles.d/cst.conf
   sudo systemd-tmpfiles --create
   ```

3. In GitHub, open **Settings → Actions → Runners → New self-hosted runner →
   Linux**. Run the download commands it shows, then register and start the
   runner:

   ```sh
   ./config.sh --url https://github.com/OWNER/REPO --token <TOKEN> --labels cst-testing --name testing
   echo 'COMPOSE_ENV_FILES=/srv/cst/system/.env' >> .env
   sudo ./svc.sh install "$USER" && sudo ./svc.sh start
   ```

4. Push a small change to a `problem/<code>` branch. The Actions tab shows the
   import, and the problem appears in the testing CMS.

When `main` changes `system/`, update `/srv/cst` (`git -C /srv/cst pull`, as the
user who owns `/srv/cst`) and rebuild the Docker images if `system/docker/`
changed.

## 4. Run the contest on the judge machine (organiser)

The judge machine runs from a plain `git clone` of your contest branch and needs
no GitHub connection at runtime.

**Host requirements:** x86-64 Linux with cgroup v2, rootful Docker Engine,
Compose v2, Bash, and Git.

Details: [Contest operations](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Contest-operations),
[nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS),
[Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment)

1. Clone the contest branch and build the Docker images:

   ```sh
   git clone -b contest/final <your-repo-url> contest
   cd contest
   docker build --target build -t cst-build:local system/docker
   docker build -t cst-cms:local system/docker
   ```

2. Configure `system/.env`. Set `PRODUCTION_PASSWORD` and
   `PRODUCTION_ADMIN_PASSWORD` (for example from `openssl rand -hex 32`):

   ```sh
   cp -n system/.env.example system/.env
   chmod 600 system/.env
   "${EDITOR:-nano}" system/.env
   ```

   Only if you plan to enable HTTPS, create `system/certs/` (`mkdir -p system/certs`)
   before the first `docker compose up` (otherwise Docker creates it owned by
   root), then follow
   [nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS).

3. Start CMS, verify the contest, and import it:

   ```sh
   docker compose -f system/compose.yaml --profile production up -d --no-build --wait
   system/scripts/check_contest.sh
   system/scripts/import_contest.sh
   ```

4. Open CMS:
   - Contestant UI: <http://localhost:8081/>
   - Admin UI: <http://localhost:8081/admin/> (user `admin`)

   By default CMS only listens on `127.0.0.1`. Read
   [exposure](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS#exposure)
   before opening it to other machines.

5. To apply later changes from `contest/final`, pull and update:

   ```sh
   git pull --ff-only
   system/scripts/update_contest.sh                 # everything
   system/scripts/update_contest.sh --task graph    # one task
   ```

**Offline judge machine:** Transfer the Docker images with `docker save` and
`docker load`, and the repository with `git bundle`. See
[Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment).

## 5. Update template tooling (organiser)

To bring in newer scripts, Docker files, or workflows from this template without
touching your problems or `contest.yaml`, stage the changes between two full
40-character upstream commit SHAs on a new branch:

```sh
system/scripts/update_template.sh https://github.com/willyistaken/Contest-Setting-Tool <OLD_SHA> <NEW_SHA>
```

Details: [Updating the template](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Updating-the-template)
