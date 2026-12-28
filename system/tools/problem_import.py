"""Import a verified TPS archive from stdin into the CMS testing contest."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cms.db import Contest, SessionGen

from contest_config import unpack_task


def import_problem(code: str) -> int:
    if os.environ.get("INSTANCE") != "testing":
        sys.exit("Problem imports require the testing service")

    with TemporaryDirectory(prefix="problem-") as directory:
        work = Path(directory)
        package = work / "problem.zip"
        with package.open("wb") as output:
            shutil.copyfileobj(sys.stdin.buffer, output)

        task = work / "task"
        unpack_task(package, task)
        with (task / "problem.json").open(encoding="utf-8") as metadata:
            if json.load(metadata).get("code") != code:
                sys.exit(f"Exported problem code must be {code}")

        with SessionGen() as session:
            contest_id = session.query(Contest.id).filter_by(name="testing").scalar()
        if contest_id is None:
            sys.exit("CMS contest 'testing' does not exist")

        return subprocess.run(
            ["cmsImportTask", "-L", "tps_task", "-u", "-c", str(contest_id), str(task)],
            check=False,
        ).returncode


if __name__ == "__main__":
    sys.exit(import_problem(sys.argv[1]))
