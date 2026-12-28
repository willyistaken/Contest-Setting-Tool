#!/usr/bin/env python3
"""Validate and manage contests using the production CMS configuration."""

import argparse
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
import zipfile

from contest_config import Manifest, unpack_bundle, unpack_task, yaml


def load_tasks(work, codes):
    from cms.db.filecacher import FileCacher
    from cms.grading.scoretypes import get_score_type
    from cms.grading.tasktypes import get_task_type
    from cmscontrib.loaders.tps import TpsTaskLoader

    cacher = FileCacher(path=str(work / "files"))
    tasks = {}
    for code in codes:
        target = work / "tasks" / code
        description = unpack_task(work / "packages" / f"{code}.zip", target)
        task = TpsTaskLoader(str(target), cacher).get_task()
        if task is None:
            raise ValueError(f"CMS could not load problem {code}.")
        if task.name != code:
            raise ValueError(f"Expected problem code {code} in the package, found {task.name}.")
        dataset = task.active_dataset
        get_task_type(dataset.task_type, dataset.task_type_parameters)
        get_score_type(
            dataset.score_type, dataset.score_type_parameters,
            {name: case.public for name, case in dataset.testcases.items()},
            task.score_precision,
        )
        dataset.description = description
        tasks[code] = task
    return tasks, cacher


def find_contest(session, manifest):
    from cms.db import Contest

    return session.query(Contest).filter_by(name=manifest.name).one_or_none()


def find_tasks(session, manifest, contest):
    from cms.db import Task

    tasks = session.query(Task).filter(Task.name.in_(manifest.problems)).all()
    for task in tasks:
        if contest is None or task.contest_id != contest.id:
            raise ValueError(f"Problem code {task.name} is already in use in CMS.")
    return {task.name: task for task in tasks}


def run(args, work):
    unpack_bundle(sys.stdin.buffer, work)
    manifest = Manifest(work / "contest.yaml", args.branch)
    if args.operation == "manifest":
        for code in manifest.problems:
            print("problem", code, sep="\n")
        for key in ("logo", "flags"):
            if key in manifest.ranking:
                print(key, manifest.ranking[key], sep="\n")
        return

    from cms.db import SessionGen
    from cms.grading.languagemanager import get_language

    manifest.validate_assets(work)
    for language in manifest.languages:
        get_language(language)
    with SessionGen() as session:
        contest = find_contest(session, manifest)
        find_tasks(session, manifest, contest)
    load_tasks(work, manifest.problems)
    print(f"Contest {manifest.name} passed preflight.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("manifest", "check"))
    parser.add_argument("branch")
    args = parser.parse_args()
    try:
        with TemporaryDirectory(prefix="contest-") as temporary:
            run(args, Path(temporary))
    except (ValueError, OSError, KeyError, yaml.YAMLError, tarfile.TarError, zipfile.BadZipFile) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
