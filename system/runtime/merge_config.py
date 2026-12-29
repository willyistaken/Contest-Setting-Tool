"""Write this container's private copy of the committed CMS config."""
import os
from pathlib import Path

import tomlkit

config = tomlkit.parse(Path(os.environ["CST_CONFIG"]).read_text())
for key in ("log", "cache", "data", "run"):
    path = Path(f"/state/{key}")
    path.mkdir(exist_ok=True)
    config["global"][key + "_dir"] = str(path)

url = os.environ["DATABASE_URL"]
if url.startswith("postgresql://"):
    url = "postgresql+psycopg2://" + url.removeprefix("postgresql://")
config["database"]["url"] = url
config["web_server"]["secret_key"] = os.environ["WEB_SECRET"]

# Web servers listen on the address the config places them on, never on all.
services = config["services"]
config["contest_web_server"]["listen_address"] = [host for host, _ in services["ContestWebServer"]]
config["admin_web_server"]["listen_address"] = services["AdminWebServer"][0][0]
Path(os.environ["CMS_CONFIG"]).write_text(tomlkit.dumps(config))
