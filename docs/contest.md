# Contest management

Run the scripts from a checkout on `contest/<name>`, with `contest.yaml`
at the Git root. Start the system's Compose `production` service first.
The scripts read the working tree and stream archives to CMS in the container.

Copy `templates/contest.yaml` to `contest.yaml` and set the contest name,
description, time zone, start and stop, and problem codes. Use ISO 8601
date-times. A time without an offset uses the contest time zone. Use an
explicit offset for a time at a daylight saving transition. The contest
template enables `C++23`, registered in CMS as `C++23 / g++`.
The other supported aliases are `C` (`C11 / gcc`), `Python3`
(`Python 3 / CPython`), `Java` (`Java / JDK`), `Rust`
(`Rust (2024 edition)`), and `Haskell` (`Haskell / ghc`).

List the codes in display order. Each code must match its directory
`problems/<code>` and the problem's exported CMS code. The scripts warn
about problem directories omitted from the list. CMS task codes are globally
unique, including codes belonging to tasks without a contest.

Run `system/scripts/check_contest.sh` to validate the manifest and ranking
assets, check CMS name availability, and run the TMT checks and CMS loader
for each listed problem.

Run `system/scripts/import_contest.sh` to create a contest, its default
group, and the listed tasks with active datasets. The import checks the
contest name and all task codes before committing the contest to CMS.
An existing contest name requires the update command.

Set `ranking.enabled: true` to have production start the contest ranking
when it detects the enabled marker. The optional `ranking.logo` points to a PNG file,
and `ranking.flags` points to a directory of flag images named for their
teams. Paths are relative to the checkout. The scripts publish these
assets as `/state/rankings/<name>/logo.png` and
`/state/rankings/<name>/flags/`. The `enabled` file in that directory
contains the CMS contest ID. Ranking defaults to disabled.

Run `system/scripts/update_contest.sh` to apply contest settings, problem
order, task packages, and ranking settings. Pass `--task CODE` to update
one listed task and leave contest settings and ranking alone. A new task
in a single-task update is appended. A full update places listed tasks
first in manifest order and keeps unlisted CMS tasks at the end in their
previous order. Neither command deletes tasks or submissions.

CMS datasets are keyed by a digest of exported file names and contents.
Repeating an unchanged update reuses the dataset. Before the contest,
updates activate the matching dataset. During the contest, updates to
existing problems stage new datasets for background judging. Activate a
staged dataset from AdminWebServer when ready. Task metadata and statements
are applied by a later update outside the contest. During the contest,
changes to contest settings, task order, or a task's submission format
are rejected. The live window includes participant delays and extra time. Updates that change an ended contest require terminal
confirmation. If ranking publication fails after the CMS commit, rerun
the full update to publish the assets.

Run `system/scripts/remove_task.sh CODE` to delete a CMS task outside the
contest window. The prompt shows how many submissions will be deleted.
Type the task code to confirm deletion of the task, datasets, and submissions. Remove the code from
`contest.yaml` if later updates should leave the task absent.

Run `system/scripts/verify_contest.sh` for the local TMT checks and CMS
preflight. For an installed contest, run
`system/scripts/verify_contest.sh --cms HIDDEN_USER REFERENCE_DIR` to also
submit reference solutions against the active CMS datasets. Create a
hidden contest participation for `HIDDEN_USER` first. The command supports
single-source tasks, waits up to five minutes for results, and fails if
compilation fails or a score differs. CMS retains the unofficial reference
submissions for inspection.

Put sources in `REFERENCE_DIR/solutions/` and provide
`REFERENCE_DIR/verification.yaml` with the expected CMS scores.

```yaml
- task: aplusb
  language: C++23
  source: model.cpp
  score: 100
```
