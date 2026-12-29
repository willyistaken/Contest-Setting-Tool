#!/usr/bin/env bash
# Run an admin command against the installation in system/.env, in a one-off
# cst-cms container on the main machine. system/tools is at /opt/tools there.
#
#   cms_tools.sh COMMAND...
#
# Scripts source this file instead, for cms_require and cms_tools.
cms_scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)

cms_error() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

cms_load() {
    local vars
    vars=$(python3 "$cms_scripts/cst_config.py" env) || exit 1
    eval "$vars"
}

# cms_require testing|production: stop unless .env names that installation.
cms_require() {
    cms_load
    [[ $CST_ENV == "$1" ]] ||
        cms_error "This needs a $1 installation, but system/.env has CST_ENV=$CST_ENV."
}

# Secrets go by environment, not the command line.
cms_tools() {
    local system=${cms_scripts%/*}
    [[ -n ${CST_ENV:-} ]] || cms_load
    # Only the main machine has the routes volume.
    [[ -f $CST_GENERATED/cms.toml ]] &&
        docker volume inspect "cst-${CST_ENV}_routes" >/dev/null 2>&1 ||
        cms_error "Run system/scripts/up.sh on this machine first; it must be the main machine."
    docker run --rm -i --init --pull never --network host \
        -e CST_CONFIG=/opt/cst/cms.toml -e INSTANCE="$CST_ENV" -e DATABASE_URL -e WEB_SECRET \
        -v "cst-${CST_ENV}_state:/state" \
        -v "$system/tools:/opt/tools:ro" \
        -v "$system/runtime:/opt/runtime:ro" \
        -v "$CST_GENERATED/cms.toml:/opt/cst/cms.toml:ro" \
        cst-cms:local bash /opt/runtime/entry.sh run "$@"
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    set -euo pipefail
    (( $# )) || cms_error 'Usage: cms_tools.sh COMMAND...'
    cms_tools "$@"
fi
