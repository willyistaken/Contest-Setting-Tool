"""Plan contest changes and preserve CMS task and dataset identities."""

from datetime import datetime, timezone


TASK_FIELDS = (
    "title", "score_mode", "feedback_level", "submission_format",
    "primary_statements", "score_precision",
)


class ConfirmationRequired(ValueError):
    pass


def contest_phase(contest):
    from cms.server.contest.phase_management import compute_actual_phase

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if any(group.phase(now) == 0 for group in contest.groups):
        return "running"
    for participation in contest.participations:
        group = participation.group
        # Protect extensions and delayed windows even in the gap before a delayed start.
        if now <= group.stop:
            continue
        _, _, _, _, stop = compute_actual_phase(
            now, group.start, group.stop, None, None,
            group.per_user_time, participation.starting_time,
            participation.delay_time, participation.extra_time,
        )
        if stop is not None and now <= stop:
            return "running"
    if any(group.phase(now) > 0 for group in contest.groups):
        return "ended"
    return "upcoming"


def configure_contest(contest, manifest, running):
    group = contest.main_group
    if group is None:
        raise ValueError("The CMS contest has no default group.")
    contest_values = {
        "description": manifest.description, "timezone": manifest.timezone,
        "languages": manifest.languages,
    }
    group_values = {"start": manifest.start, "stop": manifest.stop}
    if manifest.stop > group.analysis_start:
        if group.analysis_enabled:
            raise ValueError("Contest stop would overlap the configured CMS analysis period.")
        group_values.update(analysis_start=manifest.stop, analysis_stop=max(group.analysis_stop, manifest.stop))
    changes = [
        (obj, name, value)
        for obj, values in ((contest, contest_values), (group, group_values))
        for name, value in values.items()
        if getattr(obj, name) != value
    ]
    if running and changes:
        raise ValueError("Contest settings cannot change during the contest. Use --task to stage one problem.")
    for obj, name, value in changes:
        setattr(obj, name, value)
    return bool(changes)


def update_assets(current, incoming):
    """Update loaded statement or attachment objects by their stable key."""
    changed = False
    for name in current.keys() - incoming.keys():
        del current[name]
        changed = True
    for name in incoming.keys() - current.keys():
        current[name] = incoming.pop(name)
        changed = True
    for name in current.keys() & incoming.keys():
        if current[name].digest != incoming[name].digest:
            current[name].digest = incoming[name].digest
            changed = True
    return changed


def update_task(current, incoming, running):
    incoming_dataset = incoming.active_dataset
    matching = next((dataset for dataset in current.datasets
                     if dataset.description == incoming_dataset.description), None)
    if running and current.submission_format != incoming.submission_format:
        raise ValueError(f"{current.name}: cannot stage a changed submission format during the contest.")
    if matching is None:
        incoming.active_dataset = None
        incoming_dataset.task = None
        current.datasets.append(incoming_dataset)
        matching = incoming_dataset

    if running:
        return matching is incoming_dataset, "staged" if matching is incoming_dataset else "unchanged"

    changed = current.active_dataset is not matching
    current.active_dataset = matching
    for field in TASK_FIELDS:
        value = getattr(incoming, field)
        if getattr(current, field) != value:
            setattr(current, field, value)
            changed = True
    changed |= update_assets(current.statements, incoming.statements)
    changed |= update_assets(current.attachments, incoming.attachments)
    return changed, "active" if changed else "unchanged"


def plan_update(session, contest, manifest, existing, incoming, one_task, running):
    current_order = [task.name for task in contest.tasks]
    if one_task:
        order = current_order + [code for code in incoming if code not in existing]
    else:
        order = manifest.problems + [code for code in current_order if code not in manifest.problems]
    if running and order != current_order:
        raise ValueError("Tasks cannot be added or reordered during the contest.")
    changed = False if one_task else configure_contest(contest, manifest, running)
    results = {}
    # Evaluate the whole update before flushing pending rows.
    with session.no_autoflush:
        for code, task in incoming.items():
            current = existing.get(code)
            if current is None:
                results[code] = "added"
            else:
                task_changed, results[code] = update_task(current, task, running)
                changed |= task_changed
    normalized = any(task.num != index for index, task in enumerate(contest.tasks))
    reorder = order != current_order or normalized
    if running and normalized:
        raise ValueError("CMS task positions must be repaired before staging an update.")
    return changed or reorder, order if reorder else None, results


def apply_order(session, contest, existing, incoming, order):
    if order is None:
        return
    tasks = {**incoming, **existing}
    tasks.update((task.name, task) for task in contest.tasks)
    # Move existing positions out of the way of the unique contest/position constraint.
    offset = max((task.num or 0 for task in contest.tasks), default=0) + len(order) + 1
    for index, task in enumerate(contest.tasks):
        task.num = offset + index
    session.flush()
    for index, code in enumerate(order):
        task = tasks[code]
        task.num = index
        if task.contest is None:
            contest.tasks.append(task)
