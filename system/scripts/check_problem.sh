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
dockerfile=$(dirname -- "${BASH_SOURCE[0]}")/../docker/Dockerfile
pin=$(sed -n 's/^ARG TMT_REV=//p' "$dockerfile")
image=$(docker image inspect cst-build:local --format '{{.Id}} {{index .Config.Labels "org.cst.tmt-revision"}}' 2>/dev/null || true)
if [[ ! $pin =~ ^[0-9a-f]{40}$ || ${image#* } != "$pin" ]]; then
    echo "TMT image missing or outdated. Run docker build --target build -t cst-build:local system/docker" >&2
    exit 1
fi
source_mount=${problem_dir//\"/\"\"}

if (( $# == 2 )); then
    output=$2
    temp_zip=$(mktemp -- "$(dirname -- "$output")/.problem.XXXXXXXX")
    trap 'rm -f -- "$temp_zip"' EXIT
else
    temp_zip=/dev/null
fi

docker run --rm --pull=never --network none --cap-drop ALL \
    --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --mount "type=bind,\"source=$source_mount\",target=/source,readonly" \
    "${image%% *}" bash -euc '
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
    ' check-problem "$code" > "$temp_zip"

if (( $# == 2 )); then
    mv -fT -- "$temp_zip" "$output"
fi
