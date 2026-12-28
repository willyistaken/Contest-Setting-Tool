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

Next version: distribute services across machines. Participant provisioning is a
separate project. The local cms-docker and system-2025 clones are references only.
