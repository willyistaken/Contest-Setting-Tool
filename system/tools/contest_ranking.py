"""Manage the ranking assets consumed by the production startup script."""

from contextlib import contextmanager
import fcntl
from filecmp import cmp
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory


ROOT = Path("/state/rankings")


@contextmanager
def ranking_lock():
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT / ".contest.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@contextmanager
def stage_ranking(work, manifest, contest_id):
    with TemporaryDirectory(prefix=".contest-", dir=ROOT) as temporary:
        stage = Path(temporary)
        assets = stage / "assets"
        assets.mkdir()
        if "logo" in manifest.ranking:
            shutil.copyfile(work / "logo.png", assets / "logo.png")
        if "flags" in manifest.ranking:
            shutil.copytree(work / "flags", assets / "flags")
        if manifest.ranking.get("enabled", False):
            (assets / "enabled").write_text(f"{contest_id}\n", encoding="ascii")
        yield stage


def publish_ranking(stage, name):
    target = ROOT / name
    previous = stage / "previous"
    if target.exists():
        target.rename(previous)
    try:
        (stage / "assets").rename(target)
    except OSError:
        if previous.exists():
            previous.rename(target)
        raise


def ranking_changed(stage, name):
    target = ROOT / name
    if not target.exists():
        return True
    assets = stage / "assets"
    before = {path.relative_to(target) for path in target.rglob("*")}
    after = {path.relative_to(assets) for path in assets.rglob("*")}
    if before != after:
        return True
    for path in after:
        old, new = target / path, assets / path
        if old.is_symlink() or old.is_dir() != new.is_dir():
            return True
        if new.is_file() and not cmp(old, new, shallow=False):
            return True
    return False
