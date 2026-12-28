# Contest management

Run the scripts from a checkout on `contest/<name>`, with `contest.yaml`
at the Git root. Start the system's Compose `production` service first.
The scripts read the working tree and stream archives to CMS in the container.

Copy `templates/contest.yaml` to `contest.yaml` and set the contest name,
description, time zone, start and stop, and problem codes. Use ISO 8601
date-times. A time without an offset uses the contest time zone. Use an
explicit offset for a time at a daylight saving transition. The contest
language is `C++23`, registered in CMS as `C++23 / g++`.

List the codes in display order. Each code must match its directory
`problems/<code>` and the problem's exported CMS code. The scripts warn
about problem directories omitted from the list. CMS task codes are globally
unique, including codes belonging to tasks without a contest.

Run `system/scripts/check_contest.sh` to validate the manifest and ranking
assets, check CMS name availability, and run the TMT checks and CMS loader
for each listed problem.
