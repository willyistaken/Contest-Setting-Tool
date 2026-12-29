# Contest Setting Tool

[繁體中文](README.zh-TW.md)

Set contest problems with [TMT](https://github.com/Task-Management-Tools/tmt-cli),
judge them with [CMS](https://github.com/cms-dev/cms) in Docker.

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

## 1. Repository (organiser)

1. **Use this template** → **Create a new repository**. Make it **private**.
   Add only trusted people.

2. Point it at itself. On `main`, replace `willyistaken/Contest-Setting-Tool`
   with your `OWNER/REPO` in:
   - `.github/workflows/problem-push.yml` (`uses:` line)
   - `.github/workflows/problem-testing.yml` (`EXPECTED:`)

   and `@willyistaken` with your maintainers in `.github/CODEOWNERS`. Commit and
   push.

3. GitHub → **Settings → Actions → General** → workflow token read-only.

4. Create the contest branch.

   ```sh
   git switch -c contest/final main
   cp templates/contest.yaml contest.yaml
   nano contest.yaml   # name: final, timezone, times, languages
   git add contest.yaml
   git commit -m "Create contest final"
   git push -u origin contest/final
   ```

5. Optional: GitHub → **Settings → General → Default branch** → `contest/final`,
   so pull requests target it.

Notes:

- No branch protection assumed (free private repo). Hardening:
  [Repository settings](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#repository-settings).

## 2. Problems (setter)

1. Install TMT once: [guide](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting#local-tmt-for-problem-setters).

2. Make the problem. Use a lowercase code.

   ```sh
   git switch main && git pull
   git switch -c problem/graph
   mkdir -p problems
   cp -R examples/aplusb problems/graph
   cd problems/graph
   nano problem.yaml   # short_name: graph
   tmt gen
   tmt verify
   ```

3. Push.

   ```sh
   git add .
   git commit -m "Add graph"
   git push -u origin problem/graph
   ```

4. Open a pull request `problem/graph` → `contest/final`. Merge when checks pass.

5. Organiser: add `graph` under `problems` in `contest.yaml`, committed directly
   on `contest/final`.

Notes:

- Branch problems from `main`, not from the contest branch.
- Copy the example closest to your problem type: `examples/aplusb` (batch),
  `checker` (custom checker), `withgrader` (function + grader), `communication`
  (interactive), `outputonly`. Don't name a problem `grader`.
- Checks are capped at 8 GB, 4096 processes, 4 CPUs, 30 minutes. `CST_CHECK_*`
  in an error means a cap was hit.
- How to write a problem with TMT: [TMT guide](https://github.com/Task-Management-Tools/tmt-cli/blob/36ca7b8d8471e1337c26fe1a8e321fec3e6c0e6a/README.md),
  [problem.yaml reference](https://github.com/Task-Management-Tools/tmt-cli/blob/36ca7b8d8471e1337c26fe1a8e321fec3e6c0e6a/docs/problem-yaml.md).
- More: [Problem setting](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Problem-setting).

## 3. Testing CMS (optional)

Setters try problems here before the contest. It is a separate installation from
the judge: its own clone and `system/.env`. Use another machine if you can. On
one machine, don't run both at the same time.

Needs x86-64 Linux with cgroup v2, Docker, Compose v2, Git and Python 3.11+.

1. Get the tooling.

   ```sh
   sudo git clone -b main <your-repo-url> /srv/cst
   sudo chown -R "$USER" /srv/cst
   cd /srv/cst
   ```

2. Configure. In `system/.env`, set:
   - `CST_ENV=testing`
   - `DATABASE_URL`: replace `CHANGE_ME` with a new password
   - `WEB_SECRET`: output of `openssl rand -hex 16`
   - `ADMIN_PASSWORD`

   ```sh
   cp system/.env.example system/.env
   chmod 600 system/.env
   nano system/.env
   ```

3. Build and start.

   ```sh
   docker build --target build -t cst-build:local system/docker
   system/scripts/up.sh
   system/tests/check_sandbox.sh
   ```

4. Try it.

   ```sh
   system/scripts/import_problem.sh examples/aplusb
   ```

   Open <http://localhost:8080/>. Admin: <http://localhost:8080/admin/>, user
   `admin`.

5. Import a setter's problem by hand.

   ```sh
   git clone -b problem/graph <your-repo-url> /tmp/graph
   /srv/cst/system/scripts/import_problem.sh /tmp/graph/problems/graph
   ```

Done. Steps 6–8 make every push to `problem/<code>` import automatically.

6. Prepare the host (same user as above).

   ```sh
   sudo apt install python3 python3-yaml
   sudo usermod -aG docker "$USER"   # then log out and back in
   echo "f /run/lock/cst-testing-import.lock 0600 $USER $USER -" | sudo tee /etc/tmpfiles.d/cst.conf
   sudo systemd-tmpfiles --create
   ```

7. Add the runner. GitHub → **Settings → Actions → Runners → New self-hosted
   runner → Linux**. Run the download commands it shows, then:

   ```sh
   ./config.sh --url https://github.com/OWNER/REPO --token <TOKEN> --labels cst-testing --name testing
   echo 'COMPOSE_ENV_FILES=/srv/cst/system/.env' >> .env
   sudo ./svc.sh install "$USER"
   sudo ./svc.sh start
   ```

8. Test. Push to a `problem/<code>` branch, watch the **Actions** tab, then check
   <http://localhost:8080/>.

Notes:

- No runner? Problem pushes leave a waiting `import` job in Actions. Harmless.
- `main` changed? `git -C /srv/cst pull`, then repeat step 3.
- Stop it: `docker compose -p cst-testing down` (data is kept).
- HTTPS and more: [Testing runner](https://github.com/willyistaken/Contest-Setting-Tool/wiki/GitHub-and-testing-runner#testing-runner),
  [nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS).

## 4. Contest day (organiser)

Judge machine: x86-64 Linux with cgroup v2, Docker, Compose v2, Git and Python
3.11+. No GitHub needed after cloning.

1. Get the contest.

   ```sh
   git clone -b contest/final <your-repo-url> contest
   cd contest
   ```

2. Configure. In `system/.env`, set:
   - `CST_ENV=production`
   - `DATABASE_URL`: replace `CHANGE_ME` with a new password
   - `WEB_SECRET`: output of `openssl rand -hex 16`
   - `ADMIN_PASSWORD`

   ```sh
   cp system/.env.example system/.env
   chmod 600 system/.env
   nano system/.env
   ```

3. Build and start.

   ```sh
   docker build --target build -t cst-build:local system/docker
   system/scripts/up.sh
   system/tests/check_sandbox.sh
   ```

4. Import.

   ```sh
   system/scripts/check_contest.sh
   system/scripts/import_contest.sh
   ```

   Open <http://localhost:8081/>. Admin: <http://localhost:8081/admin/>, user
   `admin`.

5. Update after changes on `contest/final`.

   ```sh
   git pull --ff-only
   system/scripts/update_contest.sh                 # everything
   system/scripts/update_contest.sh --task graph    # one task
   ```

Notes:

- Several machines? [Multiple machines](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Multiple-machines).
- `system/` changed after `git pull`? Run `system/scripts/up.sh` again. Not
  during a contest.
- Listens on `127.0.0.1` only. Before opening it up:
  [exposure](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS#exposure).
- No internet? [Offline deployment](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Offline-deployment).
- HTTPS, timing, removing tasks: [nginx and TLS](https://github.com/willyistaken/Contest-Setting-Tool/wiki/nginx-and-TLS),
  [Contest operations](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Contest-operations).

## 5. Template updates (organiser)

1. Pull newer tooling from this template into a new branch.

   ```sh
   system/scripts/update_template.sh https://github.com/willyistaken/Contest-Setting-Tool <OLD_SHA> <NEW_SHA>
   ```

2. Review, commit, merge into `main`.

Notes:

- Never touches `problems/` or `contest.yaml`. Finding the SHAs:
  [Updating the template](https://github.com/willyistaken/Contest-Setting-Tool/wiki/Updating-the-template).
