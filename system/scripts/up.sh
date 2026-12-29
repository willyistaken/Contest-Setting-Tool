#!/usr/bin/env bash
# Build the image and run this machine's share of the installation named in
# system/.env. Run it again after changing .env, cms.*.toml or system/. With
# several machines, run it on every one, the main machine last.
set -euo pipefail

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
(( $# == 0 )) || die 'Usage: up.sh'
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

docker build -t cst-cms:local "$system/docker"
# Every machine that judges must print the same fingerprint.
docker run --rm --network none cst-cms:local cst-toolchain

mkdir -p "$system/certs"
docker compose -p "cst-$CST_ENV" -f "$CST_GENERATED/compose.json" up -d --remove-orphans
