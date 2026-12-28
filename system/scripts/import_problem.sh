#!/usr/bin/env bash
set -euo pipefail

if (( $# != 1 )); then
    echo "Usage: $0 PROBLEM_DIR" >&2
    exit 2
fi

system_dir=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
problem_dir=$(CDPATH= cd -- "$1" && pwd -P)
code=${problem_dir##*/}
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT

"$system_dir/scripts/check_problem.sh" "$problem_dir" "$work/problem.zip"

docker compose -f "$system_dir/compose.yaml" exec -T -u cmsuser testing \
    python3 /opt/tools/problem_import.py "$code" < "$work/problem.zip"
