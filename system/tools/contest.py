#!/usr/bin/env python3
"""Validate and manage contests using the production CMS configuration."""

import argparse
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
import zipfile

import yaml

from contest_config import Manifest, unpack_bundle, unpack_task
from contest_ranking import publish_ranking, ranking_changed, ranking_lock, stage_ranking
from contest_update import apply_order, ConfirmationRequired, contest_phase, plan_update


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
    return tasks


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


def lock_contests(session, *, participations=False, submissions=False):
    from sqlalchemy import text

    session.execute(text('LOCK TABLE "contests", "tasks", "groups" IN SHARE ROW EXCLUSIVE MODE'))
    if participations:
        session.execute(text("LOCK TABLE participations IN SHARE MODE"))
    if submissions:
        session.execute(text("LOCK TABLE submissions IN SHARE MODE"))


def require_contest(operation, contest, manifest):
    if operation == "import" and contest is not None:
        raise ValueError(f"Contest {manifest.name} already exists. Use update_contest.sh.")
    if operation == "update" and contest is None:
        raise ValueError(f"Contest {manifest.name} is absent in CMS. Use import_contest.sh.")


def import_contest(session, manifest, tasks):
    from cms.db import Contest, Group

    contest = Contest(
        name=manifest.name, description=manifest.description,
        timezone=manifest.timezone, languages=manifest.languages,
    )
    group = Group(
        name="default", start=manifest.start, stop=manifest.stop,
        analysis_start=max(datetime(2100, 1, 1), manifest.stop),
        analysis_stop=max(datetime(2100, 1, 1), manifest.stop),
    )
    contest.groups.append(group)
    contest.main_group = group
    for index, task in enumerate(tasks.values()):
        task.num = index
        contest.tasks.append(task)
    session.add(contest)
    return contest


def store_files(work):
    from cms.db.filecacher import FileCacher

    cacher = FileCacher()
    for blob in (work / "files").iterdir():
        cacher.put_file_from_path(str(blob), "Contest package file")


def remove_task(args, manifest):
    from cms.db import SessionGen, Submission, Task

    with SessionGen() as session:
        if args.remove_id is not None:
            lock_contests(session, participations=True, submissions=True)
        contest = find_contest(session, manifest)
        if contest is None:
            raise ValueError(f"Contest {manifest.name} is absent in CMS.")
        task = session.query(Task).filter_by(contest_id=contest.id, name=args.task).one_or_none()
        if task is None:
            raise ValueError(f"Task {args.task} is absent from contest {manifest.name}.")
        if contest_phase(contest) == "running":
            raise ValueError("Tasks cannot be removed during the contest.")
        count = session.query(Submission).filter_by(task_id=task.id).count()
        if args.remove_id is None:
            print(task.id, count)
            return
        if task.id != args.remove_id or count != args.submission_count:
            raise ValueError("The task or submission count changed. Run remove_task.sh again.")
        remaining = [other for other in contest.tasks if other is not task]
        session.delete(task)
        session.flush()
        # Flush each move in order to avoid transient duplicate positions.
        for index, other in enumerate(remaining):
            if other.num != index:
                other.num = index
                session.flush()
        session.commit()
    print(f"Removed {args.task} and {count} submission(s) from contest {manifest.name}.")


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
    if args.operation == "remove":
        remove_task(args, manifest)
        return

    from cms.db import SessionGen
    from cms.grading.languagemanager import get_language

    if args.operation == "verify":
        from contest_verify import verify_contest, wait_for_scores

        with SessionGen() as session:
            pending = verify_contest(work, manifest, find_contest(session, manifest), session, args.username)
        wait_for_scores(pending)
        return

    manifest.validate_assets(work)
    for language in manifest.languages:
        get_language(language)
    with SessionGen() as session:
        contest = find_contest(session, manifest)
        require_contest(args.operation, contest, manifest)
        find_tasks(session, manifest, contest)

    if args.task and args.task not in manifest.problems:
        raise ValueError(f"Task {args.task} is absent from contest.yaml.")
    tasks = load_tasks(work, [args.task] if args.task else manifest.problems)
    if args.operation == "check":
        print(f"Contest {manifest.name} passed preflight.")
        return

    with ranking_lock(), SessionGen() as session:
        lock_contests(session, participations=args.operation == "update")
        contest = find_contest(session, manifest)
        require_contest(args.operation, contest, manifest)
        existing = find_tasks(session, manifest, contest)
        if args.operation == "import":
            contest = import_contest(session, manifest, tasks)
            session.flush()
            with stage_ranking(work, manifest, contest.id) as stage:
                if tasks:
                    store_files(work)
                session.commit()
                publish_ranking(stage, manifest.name)
            print(f"Imported contest {manifest.name} (CMS ID {contest.id}).")
            return

        contest_id = contest.id
        phase = contest_phase(contest)
        changed, order, results = plan_update(
            session, contest, manifest, existing, tasks, args.task, phase == "running",
        )
        ranking = nullcontext() if args.task else stage_ranking(work, manifest, contest_id)
        with ranking as stage:
            publish = stage is not None and ranking_changed(stage, manifest.name)
            if (changed or publish) and phase == "ended" and not args.confirm_ended:
                raise ConfirmationRequired("This update would change an ended contest.")
            if args.confirm_ended and phase != "ended":
                raise ValueError("The contest phase changed. Run update_contest.sh again.")
            apply_order(session, contest, existing, tasks, order)
            session.flush()
            if any(result != "unchanged" for result in results.values()):
                store_files(work)
            session.commit()
            if publish:
                publish_ranking(stage, manifest.name)
        for code, result in results.items():
            print(f"{code}: {result}")
        if not changed and not publish:
            print(f"Contest {manifest.name} is up to date.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("manifest", "check", "import", "update", "remove", "verify"))
    parser.add_argument("branch")
    parser.add_argument("--task")
    parser.add_argument("--confirm-ended", action="store_true")
    parser.add_argument("--remove-id", type=int)
    parser.add_argument("--submission-count", type=int)
    parser.add_argument("--username")
    args = parser.parse_args()
    if args.task and args.operation not in ("update", "remove"):
        parser.error("--task requires update or remove")
    if args.confirm_ended and args.operation != "update":
        parser.error("--confirm-ended requires update")
    if args.operation == "remove" and not args.task:
        parser.error("remove requires --task")
    if (args.remove_id is None) != (args.submission_count is None):
        parser.error("--remove-id and --submission-count must be set together")
    if args.remove_id is not None and args.operation != "remove":
        parser.error("--remove-id and --submission-count require remove")
    if args.operation == "verify" and not args.username:
        parser.error("verify requires --username")
    try:
        with TemporaryDirectory(prefix="contest-") as temporary:
            run(args, Path(temporary))
    except ConfirmationRequired as error:
        print(error, file=sys.stderr)
        return 3
    except (ValueError, OSError, KeyError, yaml.YAMLError, tarfile.TarError, zipfile.BadZipFile) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
