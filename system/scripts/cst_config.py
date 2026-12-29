#!/usr/bin/env python3
"""Read this machine's .env and CMS config for up.sh and the admin scripts.

    cst_config.py env       print the settings as shell exports
    cst_config.py generate  check the config, then write this machine's compose
                            file and cms.toml next to the .env, in .generated/

Stdlib only: it runs on the host, Python 3.11 or later.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import socket
import sys
import tomllib
from urllib.parse import unquote, urlsplit

SYSTEM = Path(__file__).resolve().parents[1]
SERVICES = ("LogService", "ResourceService", "ScoringService", "Checker",
            "EvaluationService", "Worker", "ContestWebServer", "AdminWebServer")
SINGLE = ("LogService", "ScoringService", "EvaluationService", "AdminWebServer")
# The scoreboard uses 10000 + contest ID and 30000 + contest ID, for IDs 1-999.
SCOREBOARD_PORTS = (range(10000, 11000), range(30000, 31000))
DEFAULTS = {"testing": {"SITE_HOST": "test.localhost", "SITE_PORT": "8080"},
            "production": {"SITE_HOST": "contest.localhost", "SITE_PORT": "8081"}}


def die(message):
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def warn(message):
    print(f"Warning: {message}", file=sys.stderr)


def load_settings():
    """Return the .env settings and the directory for generated files.

    COMPOSE_ENV_FILES, as the testing runner sets it, names the .env when the
    scripts run from another checkout.
    """
    names = os.environ.get("COMPOSE_ENV_FILES")
    files = [Path(n) for n in names.split(",") if n] if names else [SYSTEM / ".env"]
    settings = {}
    for path in files:
        if not path.is_file():
            die(f"{path} is missing. Copy system/.env.example and fill it in.")
        for number, line in enumerate(path.read_text().splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.removeprefix("export ").partition("=")
            if not separator:
                die(f"{path} line {number} is not KEY=VALUE.")
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            settings[key.strip()] = value

    if settings.get("CST_ENV") not in DEFAULTS:
        die("Set CST_ENV to testing or production in system/.env.")
    if not settings.get("DATABASE_URL"):
        die("Set DATABASE_URL in system/.env.")
    if not settings.get("WEB_SECRET"):
        die("Set WEB_SECRET in system/.env.")
    # CMS wants a 16-byte AES key in hexadecimal.
    if not re.fullmatch(r"[0-9a-fA-F]{32}", settings["WEB_SECRET"]):
        die("WEB_SECRET must be 32 hexadecimal digits (openssl rand -hex 16).")
    return settings, files[0].resolve().parent / ".generated"


def database(settings):
    try:
        url = urlsplit(settings["DATABASE_URL"])
        port = url.port or 5432
    except ValueError:
        url = None
    if (url is None or url.scheme not in ("postgresql", "postgresql+psycopg2")
            or not url.hostname or not url.username or not url.password
            or not url.path.strip("/")):
        die("DATABASE_URL must look like postgresql+psycopg2://USER:PASSWORD@HOST:5432/NAME.")
    return dict(host=url.hostname, port=port, user=unquote(url.username),
                password=unquote(url.password), name=unquote(url.path.strip("/")))


def print_env():
    settings, generated = load_settings()
    exports = {key: settings.get(key, "")
               for key in ("CST_ENV", "DATABASE_URL", "WEB_SECRET", "ADMIN_PASSWORD")}
    exports["CST_GENERATED"] = str(generated)
    exports["CST_DB_PASSWORD"] = database(settings)["password"]
    for key, value in exports.items():
        print(f"export {key}={shlex.quote(value)}")


def is_local(host):
    """Whether host is one of this machine's addresses: only those can be bound."""
    try:
        found = socket.getaddrinfo(host, None, type=socket.SOCK_DGRAM)
    except OSError:
        return False
    for family, kind, _, _, address in found:
        with socket.socket(family, kind) as probe:
            try:
                probe.bind((address[0], 0, *address[2:]))
                return True
            except OSError:
                pass
    return False


def is_loopback(host):
    return host in ("localhost", "::1") or host.startswith("127.")


def join_address(host, port):
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


def check_port(port, what):
    if not isinstance(port, int) or not 0 < port < 65536:
        die(f"{what}: invalid port {port!r}.")
    if any(port in ports for ports in SCOREBOARD_PORTS):
        die(f"{what}: port {port} is reserved for the scoreboard "
            "(10000-10999 and 30000-30999).")


def read_entries(config):
    """Return (service, shard, host, port) for every entry in [services]."""
    services = config.get("services", {})
    entries = []
    for name, shards in services.items():
        if shards and name not in SERVICES:
            die(f"[services] {name} is not supported.")
        for shard, entry in enumerate(shards):
            if (not isinstance(entry, list) or len(entry) != 2
                    or not isinstance(entry[0], str) or entry[0] in ("", "0.0.0.0", "::")):
                die(f"[services] {name} shard {shard} must be [host, port].")
            check_port(entry[1], f"[services] {name} shard {shard}")
            entries.append((name, shard, *entry))
    for name in SINGLE:
        if len(services.get(name, [])) != 1:
            die(f"[services] needs exactly one {name}.")
    if not services.get("ContestWebServer"):
        die("[services] needs at least one ContestWebServer.")
    return entries


def web_listeners(config, entries):
    """The HTTP (host, port) of each web server shard."""
    cws_ports = config.get("contest_web_server", {}).get("listen_port", [])
    aws_port = config.get("admin_web_server", {}).get("listen_port")
    listeners = {}
    for name, shard, host, _ in entries:
        if name == "ContestWebServer":
            if shard >= len(cws_ports):
                die("[contest_web_server] listen_port needs one port for each ContestWebServer.")
            listeners[name, shard] = (host, cws_ports[shard])
        elif name == "AdminWebServer":
            listeners[name, shard] = (host, aws_port)
    for (name, shard), (_, port) in listeners.items():
        check_port(port, f"{name} shard {shard} listen_port")
    return listeners


def check_unique_ports(entries, listeners):
    used = {}
    for what, host, port in (
            [(f"{name} shard {shard}", host, port) for name, shard, host, port in entries]
            + [(f"{name} shard {shard} web", host, port)
               for (name, shard), (host, port) in listeners.items()]):
        if (host, port) in used:
            die(f"{what} and {used[host, port]} both use {join_address(host, port)}.")
        used[host, port] = what


def check_workers(entries, where):
    boxes = {}
    for name, shard, _, _ in entries:
        if name == "Worker":
            if shard % 64 in boxes:
                die(f"Worker shards {boxes[shard % 64]} and {shard} on {where} "
                    "share an isolate box ID (shard mod 64).")
            boxes[shard % 64] = shard


def bind(source, target):
    return dict(type="bind", source=str(source), target=target, read_only=True)


def volume(source, target, **extra):
    return dict(type="volume", source=source, target=target, **extra)


def digest(*paths):
    result = hashlib.sha256()
    for path in paths:
        result.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    return result.hexdigest()


def escape(value):
    """Keep Compose from interpolating a literal dollar sign."""
    if isinstance(value, dict):
        return {key: escape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [escape(item) for item in value]
    return value.replace("$", "$$") if isinstance(value, str) else value


def database_service(db):
    return dict(
        image="postgres:16-alpine", network_mode="host", restart="unless-stopped",
        command=escape(["postgres", "-c", f"listen_addresses={db['host']}"]),
        environment=dict(
            escape(dict(POSTGRES_USER=db["user"], POSTGRES_DB=db["name"],
                        PGPORT=str(db["port"]))),
            POSTGRES_PASSWORD="${CST_DB_PASSWORD:-}"),
        healthcheck=dict(
            test=escape(["CMD", "pg_isready", "-h", db["host"], "-p", str(db["port"]),
                         "-U", db["user"], "-d", db["name"]]),
            interval="3s", timeout="3s", retries=20),
        volumes=[volume("db", "/var/lib/postgresql/data")],
    )


def nginx_service(env, site, listeners, here):
    # Only one ContestWebServer until nginx routes by login cookie.
    servers = [listener for (name, _), listener in sorted(listeners.items())
               if name == "ContestWebServer"]
    if len(servers) > 1:
        warn("nginx sends every contestant to one ContestWebServer for now.")
    local = [listener for listener in servers if here(listener[0])]
    return dict(
        image="nginx:alpine", network_mode="host", restart="unless-stopped",
        entrypoint=["/bin/sh", "/opt/nginx/start.sh"],
        environment=escape(dict(
            site, INSTANCE=env,
            CWS_UPSTREAM=join_address(*(local or servers)[0]),
            AWS_UPSTREAM=join_address(*listeners["AdminWebServer", 0]),
            CST_CONFIG_HASH=digest(SYSTEM / "nginx" / "start.sh"))),
        volumes=escape([bind(SYSTEM / "nginx", "/opt/nginx"),
                        bind(SYSTEM / "certs", "/etc/nginx/certs")])
        + [volume("routes", "/routes", read_only=True)],
    )


def generate():
    settings, generated = load_settings()
    env = settings["CST_ENV"]
    db = database(settings)
    address = settings.get("HOST_ADDRESS", "")

    def here(host):
        return host == address if address else is_local(host)

    source = SYSTEM / f"cms.{env}.toml"
    try:
        text = source.read_bytes()
        config = tomllib.loads(text.decode())
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        die(f"{source}: {error}")
    entries = read_entries(config)
    listeners = web_listeners(config, entries)
    check_unique_ports(entries, listeners)

    mine = [entry for entry in entries if here(entry[2])]
    if not mine:
        die(f"No [services] entry in {source.name} matches this machine "
            f"({'HOST_ADDRESS=' + address if address else 'none of its addresses'}).")
    for host in {entry[2] for entry in entries}:
        check_workers([e for e in entries if e[2] == host], host)
    check_workers(mine, "this machine")
    main = any(entry[0] == "AdminWebServer" for entry in mine)

    # Each machine would look for a loopback database on itself.
    if is_loopback(db["host"]) and not all(is_loopback(e[2]) for e in entries):
        die(f"DATABASE_URL points at {db['host']}, but {source.name} places services on "
            "other addresses. Put the database's address that every machine can reach "
            "in DATABASE_URL.")
    db_here = is_loopback(db["host"]) or here(db["host"])
    if db_here:
        check_port(db["port"], "DATABASE_URL")

    site = {key: settings.get(key) or default for key, default in
            dict(DEFAULTS[env], BIND_ADDRESS="127.0.0.1", HTTP_PORT="80",
                 HTTPS_PORT="443", HTTPS_ENABLED="false").items()}
    if main:
        for key in ("SITE_PORT", "HTTP_PORT", "HTTPS_PORT"):
            if not site[key].isdigit():
                die(f"{key} must be a port number.")
            check_port(int(site[key]), key)

    runtime = SYSTEM / "runtime"
    snapshot = generated / "cms.toml"
    # CMS reads its config only at start: a changed hash recreates the container.
    code_hash = digest(source, *sorted(p for p in runtime.iterdir() if p.is_file()))

    def container(*command, **extra):
        """A container of the cst-cms image."""
        definition = dict(
            image="cst-cms:local", pull_policy="never", network_mode="host",
            restart="unless-stopped", stop_grace_period="20s",
            command=["bash", "/opt/runtime/entry.sh", *command],
            environment=dict(
                CST_CONFIG="/opt/cst/cms.toml", CST_CONFIG_HASH=code_hash, INSTANCE=env,
                # Filled in from up.sh's environment, so no secret is written here.
                DATABASE_URL="${DATABASE_URL:-}", WEB_SECRET="${WEB_SECRET:-}"),
            volumes=escape([bind(runtime, "/opt/runtime"),
                            bind(snapshot, "/opt/cst/cms.toml")])
            + [volume("state", "/state")],
        )
        definition.update(extra)
        return definition

    services, volumes = {}, {"state": {}}
    if db_here:
        services["db"] = database_service(db)
        volumes["db"] = {}

    depends = {}
    if main:
        # One-shot: `up` runs it again each time, and it changes nothing twice.
        init = container("init", restart="no")
        init["environment"]["ADMIN_PASSWORD"] = "${ADMIN_PASSWORD:-}"
        if db_here:
            init["depends_on"] = {"db": {"condition": "service_healthy"}}
        services["db-init"] = init
        depends = {"depends_on": {"db-init": {"condition": "service_completed_successfully"}}}

    for name, shard, _, _ in mine:
        extra = dict(depends)
        if name == "Worker":
            # isolate needs its own writable cgroup v2 subtree.
            extra.update(privileged=True, cgroup="private")
        elif name == "ResourceService":
            # It reports on the processes of the other containers.
            extra.update(pid="host")
        services[f"{name.lower()}-{shard}"] = container("service", name, str(shard), **extra)

    if main:
        scoreboard = container("scoreboard", **depends)
        scoreboard["volumes"].append(volume("routes", "/routes"))
        services["scoreboard"] = scoreboard
        services["nginx"] = nginx_service(env, site, listeners, here)
        volumes["routes"] = {}

    generated.mkdir(mode=0o700, exist_ok=True)
    # The containers keep the config of the last up.sh, even after a git pull.
    snapshot.write_bytes(text)
    snapshot.chmod(0o644)
    compose = dict(name=f"cst-{env}", services=services, volumes=volumes)
    (generated / "compose.json").write_text(json.dumps(compose, indent=2) + "\n")
    print(f"This machine runs ({env}): {', '.join(services)}")


if __name__ == "__main__":
    if sys.argv[1:] == ["env"]:
        print_env()
    elif sys.argv[1:] == ["generate"]:
        generate()
    else:
        die("Usage: cst_config.py env | generate")
