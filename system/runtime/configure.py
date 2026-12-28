import os
from pathlib import Path
import secrets
from urllib.parse import quote
import tomlkit

workers = int(os.environ["WORKERS"])
if not 1 <= workers <= 64:
    raise ValueError("Set 1 to 64 workers")
config = tomlkit.parse(Path("/opt/cms/config/cms.sample.toml").read_text())
for key in ("log", "cache", "data", "run"):
    config["global"][key + "_dir"] = f"/state/{key}"
    Path(f"/state/{key}").mkdir(exist_ok=True)
config["services"]["Worker"] = [["localhost", 26000 + i] for i in range(workers)]
password = quote(os.environ["PASSWORD"], safe="")
host = os.environ["INSTANCE"] + "-db"
config["database"]["url"] = f"postgresql+psycopg2://cms:{password}@{host}:5432/cms"
secret = Path("/state/web-secret")
if not secret.exists():
    secret.write_text(secrets.token_hex(32))
config["web_server"]["secret_key"] = secret.read_text()
config["contest_web_server"]["listen_address"] = ["0.0.0.0"]
config["admin_web_server"]["listen_address"] = "0.0.0.0"
for section in ("contest_web_server", "admin_web_server"):
    config[section]["num_proxies_used"] = 1
config["proxy_service"]["rankings"] = []
Path(os.environ["CMS_CONFIG"]).write_text(tomlkit.dumps(config))
