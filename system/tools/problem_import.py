"""Import a verified TPS archive from stdin into the CMS testing contest."""

import argparse
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

from contest import load_tasks, lock_contests, store_files
from contest_config import CODE
from contest_update import update_task


CONTEST_NAME = "testing"
RANKING_MARKER = Path("/state/rankings/testing/enabled")


def find_testing_target(session, code: str):
    from cms.db import Contest, Task

    contest = session.query(Contest).filter_by(name=CONTEST_NAME).one_or_none()
    if contest is None:
        raise ValueError(f"CMS contest '{CONTEST_NAME}' does not exist.")
    current = session.query(Task).filter_by(name=code).one_or_none()
    if current is not None and current.contest_id != contest.id:
        raise ValueError(
            f"Problem code {code} is already in use outside contest '{CONTEST_NAME}'."
        )
    return contest, current


def refresh_ranking(marker: Path | None = None) -> None:
    if marker is None:
        marker = RANKING_MARKER
    if marker.is_symlink():
        return
    try:
        previous = marker.stat().st_mtime_ns
    except FileNotFoundError:
        return
    target = max(time.time_ns(), previous + 1)
    os.utime(marker, ns=(target, target))


def import_problem(code: str, stream=None) -> str:
    if os.environ.get("INSTANCE") != CONTEST_NAME:
        raise ValueError("Problem imports require the testing service.")
    if not isinstance(code, str) or not CODE.fullmatch(code):
        raise ValueError(f"Invalid problem code: {code}.")

    from cms.db import SessionGen

    if stream is None:
        stream = sys.stdin.buffer

    with SessionGen() as session:
        find_testing_target(session, code)

    with TemporaryDirectory(prefix="problem-") as directory:
        work = Path(directory)
        packages = work / "packages"
        packages.mkdir()
        package = packages / f"{code}.zip"
        with package.open("wb") as output:
            shutil.copyfileobj(stream, output)

        incoming = load_tasks(work, [code])[code]

        with SessionGen() as session:
            lock_contests(session)
            contest, current = find_testing_target(session, code)
            if current is None:
                incoming.num = (
                    max(
                        (task.num for task in contest.tasks if task.num is not None),
                        default=-1,
                    )
                    + 1
                )
                contest.tasks.append(incoming)
                changed, result = True, "added"
            else:
                with session.no_autoflush:
                    changed, result = update_task(current, incoming, running=False)
            if changed:
                session.flush()
                store_files(work)
                session.commit()

    if changed:
        refresh_ranking()
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("code")
    args = parser.parse_args(argv)
    try:
        result = import_problem(args.code)
    except (ValueError, OSError, KeyError, TypeError, zipfile.BadZipFile) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(f"{args.code}: {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
