#!/usr/bin/env bash
set -euo pipefail
: "${PASSWORD:?Set a unique instance password in system/.env}"
if (( EUID == 0 )); then
    # Never change the host hierarchy. PID 1 must see its own private root.
    if [[ $(cat /proc/1/cgroup) != '0::/' || ! -w /sys/fs/cgroup/cgroup.subtree_control ]]; then
        echo 'CMS needs writable, private cgroup v2. Check Docker privileged mode and cgroup: private.' >&2
        exit 1
    fi
    cd /sys/fs/cgroup
    mkdir -p services
    echo $$ >services/cgroup.procs
    echo '+cpu +memory +pids' >cgroup.subtree_control
    cd /home/cmsuser
    chown cmsuser /state /routes
    exec runuser -u cmsuser -- bash "$0"
fi

umask 077
python /opt/runtime/configure.py
# CMS creates custom domains without IF NOT EXISTS. Only initialize a blank DB.
initialized=$(PGPASSWORD="$PASSWORD" psql -h "$INSTANCE-db" -U cms -AtX -c "SELECT to_regclass('public.contests')")
if [[ -z "$initialized" ]]; then cmsInitDB; fi
python /opt/runtime/bootstrap.py
unset PASSWORD ADMIN_PASSWORD
# Config above stays private. CMS copies contestant output into the checker's
# sandbox with the service umask, and the checker runs as another user.
umask 022
cmsLogService 0 &
cmsResourceService 0 -a ALL &
# nginx reaches the scoreboard over the Compose network.
RANKING_BIND=0.0.0.0 python /opt/runtime/ranking.py &
wait -n
exit 1
