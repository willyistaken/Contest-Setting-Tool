#!/usr/bin/env bash
set -euo pipefail
: "${PASSWORD:?Set a unique instance password in system/.env}"
# Enable controllers only in this container's private cgroup namespace.
if (( EUID == 0 )); then
    [[ $(cat /proc/1/cgroup) == '0::/' ]] || exit 1
    {
        cd /sys/fs/cgroup
        mkdir -p services
        echo $$ >services/cgroup.procs
        echo '+cpu +memory +pids' >cgroup.subtree_control
        cd - >/dev/null
    }
    chown cmsuser /state /routes
    exec runuser -u cmsuser -- bash "$0"
fi
umask 077
python /opt/runtime/configure.py
# CMS creates custom domains without IF NOT EXISTS. Only initialize a blank DB.
initialized=$(PGPASSWORD="$PASSWORD" psql -h "$INSTANCE-db" -U cms -AtX -c "SELECT to_regclass('public.contests')")
if [[ -z "$initialized" ]]; then cmsInitDB; fi
python /opt/runtime/bootstrap.py
unset PASSWORD
cmsLogService 0 &
cmsResourceService 0 -a ALL &
python /opt/runtime/ranking.py &
wait -n
exit 1
