# Single-machine contest template

This repository is the template. Keep infrastructure, scripts and workflows on
protected main. Problem branches change only their own problems/<code> directory.
A successful push verifies hashes and verdicts, then deploys to the testing CMS.
Pull requests only validate. Merge a problem into any contest/<name> branch to
select a revision. The administrator controls inclusion and order in contest.yaml.
Git never deploys to the official CMS automatically.

Run either or both Docker Compose profiles. Testing and production have separate
PostgreSQL databases, credentials, workers and storage. All official contests share
production, so a task code can belong to only one official contest at a time.
Use the same task code in testing. Route traffic through nginx with optional TLS
and give each contest its own ranking data.

Keep setters on upstream TMT. Commit testcase hashes and any finished statement
PDFs. Administrator entry points are Bash scripts with containerized dependencies.
Validate before importing, skip unchanged tasks, stage live contest dataset changes,
and require explicit removal. Manual judging verification stays separate from CI.

Next version: distribute services across machines, below. Participant
provisioning is a separate project. The local cms-docker and system-2025 clones are references only.

## Next version: multi-machine

Run one container per CMS service, so a restart touches one service, and place
services on any machine. Testing and single-machine production are the same
design with every service on one host. There is no separate single-container mode.

### Placement

- CMS's own config is the topology. `system/cms.production.toml` and
  `system/cms.testing.toml` live on main, hold no secrets, and their `[services]`
  section says which host runs each service. Placement is independent of contests:
  one installation runs many contests.
- Every machine has a clone and `system/.env`: `CST_ENV` (testing or production),
  `HOST_ADDRESS`, `DATABASE_URL`, `WEB_SECRET` and the admin password.
  `DATABASE_URL` and `WEB_SECRET` are the same on every machine.
- `system/scripts/up.sh` always builds the image (cached when unchanged), takes
  the entries whose host is `HOST_ADDRESS` (fallback: the machine's addresses,
  error if none match), writes a compose file for this machine and runs
  `docker compose up -d --remove-orphans`. Services moved away are removed.
- Every container uses the same cst-cms image, host networking,
  `restart: unless-stopped` and runs one CMS service. Its entry point merges the
  secrets into a private runtime copy of the config. One container per Worker,
  privileged, with private cgroup v2.
- Each machine runs a ResourceService without `-a`, for the admin Resource usage
  page. Checker stays.
- Main is the machine hosting AdminWebServer. It also runs nginx, the scoreboard
  container and the short-lived tools container that admin scripts and the
  testing import use.
- The database is either the bundled postgres, started only on the machine named
  in `DATABASE_URL`, or external (for example Cloud SQL). Every machine, workers
  included, must reach it. Main initializes it once from the tools container.
- CMS reads its config only at start. After any change to a `cms.toml`, run
  `git pull && system/scripts/up.sh` on every machine, main last. This interrupts
  judging, so avoid it during a contest.

### up.sh checks

Refuse to start unless `DATABASE_URL` and `WEB_SECRET` are set, this machine
matches at least one entry, no two Workers on one host share an isolate box id
(shard mod 64), and no configured port is in the scoreboard ranges (10000 + id,
30000 + id). Warn when the clock is not synchronized.

### Web servers

nginx upstreams for ContestWebServer and AdminWebServer come from `cms.toml`.
Keep each contestant on one ContestWebServer: route by the CMS login cookie, by
IP before login. Notifications live in one process, and a school lab often shares
one NAT address, so IP alone would pile a lab onto one server.

### Scoreboard

One container on main runs `ranking.py`: a ProxyService and RankingWebServer
pair per enabled contest. They are not in `cms.toml`, so adding a contest never
changes placement. Extend patch 0002 so the sweep remembers the score it sent,
not only the submission id, and resends changed scores. Rejudges then reach the
scoreboard within 10 seconds. No notification patch, no relay.

### Toolchain

Every machine builds its own image. Pin the Ubuntu package snapshot
(snapshot.ubuntu.com) next to CMS, isolate and TMT, so builds on different days
get the same compilers. `up.sh` prints a toolchain fingerprint to compare across
machines.

### Testing

Testing uses the same path with an all-localhost `cms.testing.toml`. Testing and
production may share a host but not run at once: they use the same ports, so the
second fails to start. Volumes are named per installation, so data never mixes.
The compose profiles go away.

### Deferred

The private network between machines, and its documentation. CMS RPC is
unauthenticated, so any peer can stop a service, and postgres must be reachable
by every machine: keep both off public networks. Machines need synchronized clocks.

### Migration and verification

Start fresh. Move old data with `pg_dump` and `pg_restore` if needed.
Verify in an isolated environment, never the development host's Docker: two
simulated machines, one with main and the database, the other with Workers and
one ContestWebServer, then run all five examples through `verify_contest`.
Before a real contest, run the same check once on real machines.
