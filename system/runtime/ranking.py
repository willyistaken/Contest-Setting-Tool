"""One isolated ranking process pair for each enabled contest."""
import os
from pathlib import Path
import re
import secrets
import subprocess
import time

import tomlkit

routes = Path("/routes")
running = {}


def start(marker, contest_id):
    name = marker.parent.name
    data = Path("/state/boards") / name
    data.mkdir(parents=True, exist_ok=True)
    for item in ("logo.png", "flags"):
        link = data / item
        if not link.is_symlink():
            link.symlink_to(marker.parent / item)
    port = 10000 + contest_id
    password = secrets.token_hex(32)
    ranking = dict(bind_address="0.0.0.0", http_port=port, username="cms",
                   password=password, lib_dir=str(data), log_dir=str(data / "log"))
    server = data / "ranking.toml"
    server.write_text(tomlkit.dumps(ranking))
    config = tomlkit.parse(Path(os.environ["CMS_CONFIG"]).read_text())
    config["services"]["ProxyService"] = [["localhost", 30000 + contest_id]]
    config["proxy_service"]["rankings"] = [f"http://cms:{password}@localhost:{port}/"]
    proxy = data / "cms.toml"
    proxy.write_text(tomlkit.dumps(config))
    web = subprocess.Popen(["cmsRankingWebServer"], env=dict(os.environ, CMS_RANKING_CONFIG=str(server)))
    relay = subprocess.Popen(["cmsProxyService", "0", "-c", str(contest_id)],
                             env=dict(os.environ, CMS_CONFIG=str(proxy)))
    (routes / name).write_text(str(port))
    return web, relay


while True:
    wanted = {}
    for marker in Path("/state/rankings").glob("*/enabled"):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", marker.parent.name):
            continue
        try:
            wanted[marker] = (int(marker.read_text()), marker.stat().st_mtime_ns)
        except (FileNotFoundError, ValueError):
            continue
    for marker, (version, processes) in list(running.items()):
        if wanted.get(marker) != version or any(p.poll() is not None for p in processes):
            for proc in processes:
                proc.terminate()
            for proc in processes:
                proc.wait()
            del running[marker]
    for marker, version in wanted.items():
        if marker not in running:
            running[marker] = version, start(marker, version[0])
    for route in routes.iterdir():
        if route.name not in {marker.parent.name for marker in running}:
            route.unlink()
    time.sleep(3)
