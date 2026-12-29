#!/usr/bin/env bash
# Build the image and run this machine's share of the installation named in
# system/.env. Run it again after changing .env, cms.*.toml or system/. With
# several machines, run it on every one, the main machine last.
#
#   up.sh [--no-build]
#
# --no-build runs the cst-cms:local already here, for a machine without internet
# that got its images by docker load.
set -euo pipefail

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
build=true
if [[ ${1:-} == --no-build ]]; then
    build=false
    shift
fi
(( $# == 0 )) || die 'Usage: up.sh [--no-build]'
scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
system=$(dirname -- "$scripts")

vars=$(python3 "$scripts/cst_config.py" env)
eval "$vars"
python3 "$scripts/cst_config.py" generate

# Both installations use the same ports, so on one machine the services of one
# would answer the other's.
other=testing
[[ $CST_ENV != testing ]] || other=production
running=$(docker ps -q --filter "label=com.docker.compose.project=cst-$other")
[[ -z $running ]] || die "cst-$other is running here. Stop it first: docker compose -p cst-$other down"

if [[ $(timedatectl show -p NTPSynchronized --value 2>/dev/null || true) != yes ]]; then
    echo 'Warning: the clock is not known to be synchronized (NTP).' >&2
fi

if $build; then
    docker build -t cst-cms:local "$system/docker"
else
    docker image inspect cst-cms:local >/dev/null 2>&1 ||
        die 'cst-cms:local is missing. Load it with docker load, or run up.sh without --no-build.'
fi
# Every machine that judges must print the same fingerprint.
docker run --rm --network none cst-cms:local cst-toolchain

mkdir -p "$system/certs"
docker compose -p "cst-$CST_ENV" -f "$CST_GENERATED/compose.json" up -d --remove-orphans
