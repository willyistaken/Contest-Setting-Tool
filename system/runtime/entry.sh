#!/usr/bin/env bash
# Entry point of every cst-cms container. A container runs exactly one of:
#   service NAME SHARD   one CMS service listed in cms.toml
#   scoreboard           ranking.py
#   init                 create the schema in a blank database, add the admin
#   run COMMAND...       an admin tool (the tools container)
# It reads the committed config at $CST_CONFIG and DATABASE_URL and WEB_SECRET.
set -euo pipefail

usage() { echo 'Usage: entry.sh service NAME SHARD | scoreboard | init | run COMMAND...' >&2; exit 2; }
(( $# )) || usage
: "${CST_CONFIG:?}" "${DATABASE_URL:?Set DATABASE_URL in system/.env}" "${WEB_SECRET:?Set WEB_SECRET in system/.env}"

if (( EUID == 0 )); then
    # Workers need a cgroup subtree for isolate.
    if [[ "$1 ${2:-}" == 'service Worker' ]]; then
        # Never change the host hierarchy. PID 1 must see its own private root.
        if [[ $(cat /proc/1/cgroup) != '0::/' || ! -w /sys/fs/cgroup/cgroup.subtree_control ]]; then
            echo 'CMS needs writable, private cgroup v2. Check Docker privileged mode and cgroup: private.' >&2
            exit 1
        fi
        mkdir -p /sys/fs/cgroup/services
        echo $$ >/sys/fs/cgroup/services/cgroup.procs
        echo '+cpu +memory +pids' >/sys/fs/cgroup/cgroup.subtree_control
    fi
    chown cmsuser /state
    [[ ! -d /routes ]] || chown cmsuser /routes
    cd /home/cmsuser
    # setpriv execs, so signals from Docker reach the service itself.
    HOME=/home/cmsuser exec setpriv --reuid=cmsuser --regid=cmsuser --init-groups bash "$0" "$@"
fi

umask 077
python /opt/runtime/merge_config.py
unset DATABASE_URL WEB_SECRET
# The config above stays private. CMS copies contestant output into the
# checker's sandbox with the service umask, and the checker runs as another user.
umask 022

case $1 in
    service)
        (( $# == 3 )) || usage
        args=("$3")
        case $2 in
            ContestWebServer|EvaluationService) args+=(-c ALL) ;;
            LogService|ResourceService|ScoringService|Checker|Worker|AdminWebServer) ;;
            *) usage ;;
        esac
        exec "cms$2" "${args[@]}"
        ;;
    scoreboard) exec python /opt/runtime/ranking.py ;;
    init)
        python /opt/runtime/init_db.py
        exec python /opt/runtime/bootstrap.py
        ;;
    run)
        shift
        (( $# )) || usage
        exec "$@"
        ;;
    *) usage ;;
esac
