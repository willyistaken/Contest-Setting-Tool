#!/usr/bin/env bash
# Deliberately hit a small memory limit in a reserved command-line box.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose exec -T -u cmsuser testing bash -eu <<'CHECK'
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
