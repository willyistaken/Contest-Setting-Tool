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
cmsInitDB
python /opt/runtime/bootstrap.py
unset PASSWORD
cmsLogService 0 &
cmsResourceService 0 -a ALL &
if [[ -f /opt/runtime/ranking.py ]]; then python /opt/runtime/ranking.py & fi
wait -n
exit 1
