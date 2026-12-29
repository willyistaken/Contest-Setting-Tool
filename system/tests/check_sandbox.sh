#!/usr/bin/env bash
# Deliberately hit a small memory limit in a reserved command-line box, inside a
# running Worker of this machine: that container is what judges.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/../scripts/cms_tools.sh"
cms_load
workers=$(docker ps --filter "label=com.docker.compose.project=cst-$CST_ENV" \
    --format '{{.Label "com.docker.compose.service"}} {{.ID}}')
worker=$(awk '$1 ~ /^worker-/ { print $2; exit }' <<<"$workers")
[[ -n $worker ]] ||
    cms_error "No cst-$CST_ENV Worker is running on this machine. Run system/scripts/up.sh on one that has a Worker."
docker exec -i -u cmsuser "$worker" bash -eu <<'CHECK'
isolate --version
box=975
isolate --box-id=$box --cg --init
meta=$(mktemp)
trap 'isolate --box-id=$box --cg --cleanup; rm -f "$meta"' EXIT
if isolate --box-id=$box --cg --cg-mem=24576 -M "$meta" --run -- \
    /usr/bin/python3 -c 'bytearray(64 * 1024 * 1024)'; then
    echo 'Memory limit did not take effect' >&2
    exit 1
fi
grep -qx 'cg-oom-killed:1' "$meta"
echo 'PASS: isolate stopped a 64 MiB allocation at the 24 MiB cgroup limit.'
CHECK
