"""Submit reference solutions as a hidden participant and check CMS scores."""

from datetime import datetime, timezone
from math import isclose, isfinite
import sys
import time

import yaml

from contest_config import archive_path, unpack_task, LANGUAGES, ManifestLoader


def verify_contest(work, manifest, contest, session, username):
    from cms.db import File, Participation, Submission, User
    from cms.db.filecacher import FileCacher

    if contest is None:
        raise ValueError(f"Contest {manifest.name} is absent in CMS.")
    participant = (
        session.query(Participation).join(User)
        .filter(Participation.contest_id == contest.id, User.username == username)
        .one_or_none()
    )
    if participant is None or not participant.hidden:
        raise ValueError("CMS verification requires an existing hidden participant in this contest.")
    references = yaml.load((work / "verification.yaml").read_text(encoding="utf-8"), Loader=ManifestLoader)
    if not isinstance(references, list) or not references:
        raise ValueError("verification.yaml must contain a nonempty list of references.")

    tasks = {task.name: task for task in contest.tasks if task.name in manifest.problems}
    prepared = []
    checked = set()
    for reference in references:
        if not isinstance(reference, dict) or reference.keys() != {"task", "language", "source", "score"}:
            raise ValueError("Each reference needs task, language, source and score.")
        code = reference["task"]
        if not isinstance(code, str) or code not in tasks:
            raise ValueError(f"Reference task {code} must be listed and present in CMS.")
        task = tasks[code]
        if not task.active_dataset or len(task.submission_format) != 1 or "%l" not in task.submission_format[0]:
            raise ValueError(f"{code}: verification requires an active dataset and one source file.")
        if code not in checked:
            expected = unpack_task(work / "packages" / f"{code}.zip", work / "tasks" / code)
            if task.active_dataset.description != expected:
                raise ValueError(f"{code}: the active CMS dataset differs from the checked package.")
            checked.add(code)
        alias = reference["language"]
        if not isinstance(alias, str) or LANGUAGES.get(alias) not in contest.languages:
            raise ValueError(f"{code}: reference language must be enabled in CMS.")
        score = reference["score"]
        if type(score) not in (int, float) or not isfinite(score) or score < 0:
            raise ValueError(f"{code}: expected score must be a finite nonnegative number.")
        if not isinstance(reference["source"], str):
            raise ValueError(f"{code}: reference source must be a path relative to solutions/.")
        source = work / "solutions" / archive_path(reference["source"])
        if not source.is_file():
            raise ValueError(f"Missing reference solution: {reference['source']}")
        prepared.append((task, source, LANGUAGES[alias], score))

    cacher = FileCacher()
    pending = {}
    for task, source, language, score in prepared:
        digest = cacher.put_file_from_path(str(source), "Contest reference solution")
        submission = Submission(
            timestamp=datetime.now(timezone.utc).replace(tzinfo=None),
            language=language, participation=participant, task=task, official=False,
            comment="Contest reference verification",
            opaque_id=Submission.generate_opaque_id(session, participant.id),
        )
        submission.files[task.submission_format[0]] = File(task.submission_format[0], digest)
        session.add(submission)
        session.flush()
        pending[(submission.id, task.active_dataset_id)] = (task.name, source.name, score)
    session.commit()
    return pending


def wait_for_scores(pending):
    from cms.db import SessionGen, SubmissionResult
    from cmscontrib.AddSubmission import maybe_send_notification

    for submission_id, _ in pending:
        maybe_send_notification(submission_id)
    end = time.monotonic() + 300
    passed = True
    while pending:
        with SessionGen() as session:
            for identity, (code, source, expected) in list(pending.items()):
                result = SubmissionResult.get_from_id(identity, session)
                if result is None:
                    continue
                if result.compilation_failed():
                    print(f"{code}/{source}: compilation failed", file=sys.stderr)
                    passed = False
                elif not result.scored():
                    continue
                else:
                    match = isclose(result.score, expected, rel_tol=0, abs_tol=1e-6)
                    print(f"{code}/{source}: score {result.score}, expected {expected}")
                    passed &= match
                del pending[identity]
        if pending:
            if time.monotonic() >= end:
                ids = ", ".join(str(submission_id) for submission_id, _ in pending)
                raise ValueError(f"CMS did not score reference submissions {ids} within five minutes.")
            time.sleep(2)
    if not passed:
        raise ValueError("One or more CMS reference submissions failed verification.")
