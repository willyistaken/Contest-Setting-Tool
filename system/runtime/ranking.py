"""One isolated ranking process pair for each enabled contest."""
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import tomlkit
from cms.db import Contest, SessionGen
from sqlalchemy.orm import joinedload
from cms.db import Participation

routes = Path("/routes")
# nginx runs on the same machine, so loopback is enough.
bind = os.environ.get("RANKING_BIND", "127.0.0.1")
running = {}


def ranking_version(marker):
    """ProxyService sends metadata only at startup, and caches sent scores."""
    contest_id = int(marker.read_text())
    # up.sh keeps CMS services out of ports 10000-10999 and 30000-30999.
    if not 0 < contest_id <= 999:
        print(f"No scoreboard for {marker.parent.name}: contest ID {contest_id} is above 999",
              file=sys.stderr, flush=True)
        return None
    with SessionGen() as db:
        contest = db.query(Contest).options(
            joinedload(Contest.participations).joinedload(Participation.user),
            joinedload(Contest.participations).joinedload(Participation.team),
        ).filter_by(id=contest_id, name=marker.parent.name).one_or_none()
        if not contest:
            return None
        group = contest.main_group
        users = sorted((p.id, p.hidden, p.user.username, p.user.first_name,
                        p.user.last_name, p.team.code if p.team else None,
                        p.team.name if p.team else None) for p in contest.participations)
        tasks = [(t.id, t.name, t.num, t.title, t.active_dataset_id, t.score_precision,
                  t.score_mode) for t in contest.tasks]
        return (contest_id, marker.stat().st_mtime_ns, contest.description,
                contest.score_precision, group.start, group.stop, users, tasks)


def start(marker, contest_id):
    name = marker.parent.name
    # Reconstruct the derived cache from CMS, including removals. Never reuse
    # stale tasks or submissions from a previous dataset or participant list.
    cache = TemporaryDirectory(prefix="ranking-")
    data = Path(cache.name)
    for item in ("logo.png", "flags"):
        link = data / item
        if not link.is_symlink():
            link.symlink_to(marker.parent / item)
    port = 10000 + contest_id
    password = secrets.token_hex(32)
    ranking = dict(bind_address=bind, http_port=port, username="cms",
                   password=password, lib_dir=str(data), log_dir=str(data / "log"))
    server = data / "ranking.toml"
    server.write_text(tomlkit.dumps(ranking))
    config = tomlkit.parse(Path(os.environ["CMS_CONFIG"]).read_text())
    config["services"]["ProxyService"] = [["127.0.0.1", 30000 + contest_id]]
    config["proxy_service"]["rankings"] = [f"http://cms:{password}@127.0.0.1:{port}/"]
    proxy = data / "cms.toml"
    proxy.write_text(tomlkit.dumps(config))
    web = subprocess.Popen(["cmsRankingWebServer"], env=dict(os.environ, CMS_RANKING_CONFIG=str(server)))
    relay = subprocess.Popen(["cmsProxyService", "0", "-c", str(contest_id)],
                             env=dict(os.environ, CMS_CONFIG=str(proxy)))
    (routes / name).write_text(str(port))
    return (web, relay), cache


# This is PID 1 in its container, where SIGTERM is ignored unless handled.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

while True:
    wanted = {}
    for marker in Path("/state/rankings").glob("*/enabled"):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", marker.parent.name):
            continue
        try:
            if version := ranking_version(marker):
                wanted[marker] = version
        except (FileNotFoundError, ValueError):
            continue
    for marker, (version, processes, cache) in list(running.items()):
        if wanted.get(marker) != version or any(p.poll() is not None for p in processes):
            for proc in processes:
                proc.terminate()
            for proc in processes:
                proc.wait()
            cache.cleanup()
            del running[marker]
    for marker, version in wanted.items():
        if marker not in running:
            running[marker] = (version, *start(marker, version[0]))
    for route in routes.iterdir():
        if route.name not in {marker.parent.name for marker in running}:
            route.unlink()
    time.sleep(3)
