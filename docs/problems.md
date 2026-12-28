# Preparing and importing problems

[examples/aplusb](../examples/aplusb) is a TMT CMS batch problem using C++23.
Use the task code as the directory name and as `short_name` in `problem.yaml`.
Set `judge_convention: cms`. The example includes a generator, a validator,
a reference solution, and a deliberately incorrect solution with an expected
verdict. Commit `testcases/hash.json` with the problem sources. TMT exports
statement PDFs from `statement/` under their locale names, such as
`statement/en_US.pdf`. The example has a Markdown statement for setters.

## Verify and export

Build the local build image from the repository root.

```sh
docker build --target build -t cst-build:local system/docker
```

```sh
system/scripts/check_problem.sh examples/aplusb
system/scripts/check_problem.sh examples/aplusb /tmp/aplusb.zip
```

The script checks the task code, then runs `tmt gen --verify-hash`, `tmt
verify`, and `tmt export` in a disposable container with networking disabled
and the source mounted read-only. When you supply an output path, the script
writes the verified TPS ZIP there after all checks pass.

After intentional changes to generated inputs or answers, run `tmt gen` in a
writable working copy using the same TMT version and toolchain. Review and
commit the resulting `testcases/hash.json`, then run the check again.

## Import into testing

With the Compose `testing` service running and the CMS contest named
`testing` provisioned, import the example.

```sh
system/scripts/import_problem.sh examples/aplusb
```

The script verifies and exports the problem, then streams the ZIP to the
`testing` service. The importer refuses to run outside `testing`, validates
the task code and archive contents, rejects task codes already owned outside
the `testing` contest, and loads the package through the CMS TPS loader.
Datasets are keyed by a SHA-256 digest of the exported file names and
contents. An unchanged re-import skips database writes and leaves the testing
ranking process untouched. When the package changes, the importer adds a new
dataset (or reuses one matching an earlier digest), activates it, and updates
task metadata, statements, and attachments without overwriting prior datasets
or their submission results. A failed check leaves CMS untouched, and a failed
database import rolls back. After a committed change, the importer touches
`/state/rankings/testing/enabled` so the testing ranking process refreshes.

See [TMT configuration and commands](https://github.com/Task-Management-Tools/tmt-cli),
the [TMT CMS exporter](https://github.com/Task-Management-Tools/tmt-cli/blob/36ca7b8d8471e1337c26fe1a8e321fec3e6c0e6a/internal/exporters/cms_tps.py),
and the [CMS TPS loader](https://github.com/cms-dev/cms/blob/d7649966f4a7a985ad5ff5d291ddba81927c2bc0/cmscontrib/loaders/tps.py).
