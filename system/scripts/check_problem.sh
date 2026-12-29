#!/usr/bin/env bash
set -euo pipefail

if (( $# < 1 || $# > 2 )); then
    echo "Usage: $0 PROBLEM_DIR [OUTPUT_ZIP]" >&2
    exit 2
fi

problem_dir=$(CDPATH= cd -- "$1" && pwd -P)
code=${problem_dir##*/}
if [[ ! $code =~ ^[A-Za-z0-9_-]+$ ]]; then
    echo "Invalid problem directory name: $code" >&2
    exit 2
fi

# Outer safety net around setter-controlled code. TMT still enforces the
# per-solution limits inside the container.
memory=${CST_CHECK_MEMORY:-8g}
pids=${CST_CHECK_PIDS:-4096}
cpus=${CST_CHECK_CPUS:-}
time_limit=${CST_CHECK_TIMEOUT:-1800}
if [[ -z $cpus ]]; then
    cpus=$(nproc)
    if (( cpus > 4 )); then cpus=4; fi
fi
require() {
    if [[ ! $2 =~ $3 ]]; then
        echo "Invalid $1: '$2' (expected $4)" >&2
        exit 2
    fi
}
require CST_CHECK_MEMORY "$memory" '^[1-9][0-9]{0,8}[mg]$' 'an integer followed by m or g, such as 8g'
require CST_CHECK_PIDS "$pids" '^[1-9][0-9]{0,6}$' 'a positive integer'
require CST_CHECK_CPUS "$cpus" '^([1-9][0-9]{0,3}(\.[0-9]{1,2})?|0\.([1-9][0-9]?|0[1-9]))$' 'a positive number'
require CST_CHECK_TIMEOUT "$time_limit" '^[1-9][0-9]{0,5}$' 'a positive number of seconds'

dockerfile=$(dirname -- "${BASH_SOURCE[0]}")/../docker/Dockerfile
pin=$(sed -n 's/^ARG TMT_REV=//p' "$dockerfile")
image=$(docker image inspect cst-build:local --format '{{.Id}} {{index .Config.Labels "org.cst.tmt-revision"}}' 2>/dev/null || true)
if [[ ! $pin =~ ^[0-9a-f]{40}$ || ${image#* } != "$pin" ]]; then
    echo "TMT image missing or outdated. Run docker build --target build -t cst-build:local system/docker" >&2
    exit 1
fi
source_mount=${problem_dir//\"/\"\"}

temp_zip=/dev/null
container="cst-check-$code-$$-$RANDOM$RANDOM"
created=

# Stopping the docker client does not stop the container, so always remove it.
cleanup() {
    trap '' INT TERM HUP
    if [[ -n $created ]]; then docker rm -f "$container" >/dev/null 2>&1 || true; fi
    wait
    if [[ $temp_zip != /dev/null ]]; then rm -f -- "$temp_zip"; fi
}
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

if (( $# == 2 )); then
    output=$2
    temp_zip=$(mktemp -- "$(dirname -- "$output")/.problem.XXXXXXXX")
fi

# The inner timeout still stops the container if this script is SIGKILLed.
created=1
docker create --name "$container" --label org.cst.check=1 --rm --init \
    --pull=never --log-driver none --network none --cap-drop ALL \
    --memory "$memory" --memory-swap "$memory" --pids-limit "$pids" --cpus "$cpus" \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --mount "type=bind,\"source=$source_mount\",target=/source,readonly" \
    "${image%% *}" timeout --signal=KILL "$time_limit" bash -euc '
        # Explain failures caused by the container limits, using builtins only
        # because no new process may be available.
        report_limits() {
            status=$?
            (( status )) || return 0
            while read -r key value; do
                if [[ $key == oom_kill ]] && (( value )); then
                    echo "Memory limit reached (CST_CHECK_MEMORY)" >&2
                fi
            done < /sys/fs/cgroup/memory.events
            while read -r key value; do
                if [[ $key == max ]] && (( value )); then
                    echo "Process limit reached (CST_CHECK_PIDS)" >&2
                fi
            done < /sys/fs/cgroup/pids.events
        }
        trap report_limits EXIT
        work=$(mktemp -d)
        mkdir "$work/$1"
        cp -R /source/. "$work/$1/"
        cd "$work/$1"
        python3 - "$1" >&2 <<\PY
import sys

import yaml

with open("problem.yaml", encoding="utf-8") as source:
    config = yaml.safe_load(source)
if not isinstance(config, dict) or config.get("short_name") != sys.argv[1]:
    sys.exit(f"problem.yaml short_name must match directory name {sys.argv[1]}")
if config.get("judge_convention") != "cms":
    sys.exit("problem.yaml must set judge_convention: cms")
PY
        # TMT embeds file modes in attachment ZIPs. Mirror Git executable bits
        # across checkouts with different umasks in this disposable copy.
        umask 022
        if [[ -f public/files ]]; then chmod -R u+rwX,go+rX,go-w .; fi
        tmt gen --verify-hash >&2
        tmt verify >&2
        if [[ -f public/files ]]; then tmt make-public >&2; fi
        tmt export "$work/problem.zip" >&2
        python3 - "$work/problem.zip" "$1" >&2 <<\PY
import json
import sys
from zipfile import ZipFile

with ZipFile(sys.argv[1]) as archive:
    with archive.open("problem.json") as problem:
        if json.load(problem).get("code") != sys.argv[2]:
            sys.exit(f"Exported problem code must be {sys.argv[2]}")
    if bad_member := archive.testzip():
        sys.exit(f"Exported ZIP contains a corrupt member: {bad_member}")
PY
        cat "$work/problem.zip"
    ' check-problem "$code" >/dev/null

# Run the client in the background so signal traps fire without waiting for it.
started=$SECONDS
timeout --signal=KILL "$(( time_limit + 60 ))" docker start --attach "$container" > "$temp_zip" &
status=0
wait "$!" || status=$?
if (( status )); then
    if (( SECONDS - started >= time_limit )); then
        echo "Problem check exceeded CST_CHECK_TIMEOUT (${time_limit}s)" >&2
    else
        echo "Problem check failed with status $status" >&2
    fi
    exit "$status"
fi

if (( $# == 2 )); then
    mv -fT -- "$temp_zip" "$output"
fi
