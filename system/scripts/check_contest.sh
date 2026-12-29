#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/cms_tools.sh"

contest_error() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

contest_setup() {
    scripts=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
    root=$(git rev-parse --show-toplevel)
    branch=$(git -C "$root" symbolic-ref --quiet --short HEAD) ||
        contest_error 'Check out a contest/<name> branch.'
    [[ $branch =~ ^contest/[A-Za-z0-9_-]+$ ]] ||
        contest_error 'Check out a contest/<name> branch.'
    [[ -f "$root/contest.yaml" && ! -L "$root/contest.yaml" ]] ||
        contest_error 'The checkout must contain a regular contest.yaml file.'
    cms_require production
}

contest_cms() {
    cms_tools python /opt/tools/contest.py "$@"
}

contest_bundle() {
    local task=${1:-} kind value problem

    cp -- "$root/contest.yaml" "$work/contest.yaml"
    tar -C "$work" -cf - contest.yaml |
        contest_cms manifest "$branch" > "$work/manifest"

    mkdir -- "$work/packages"
    local -a selected=()
    local -A listed=()
    while IFS= read -r kind && IFS= read -r value; do
        case $kind in
            problem)
                listed["$value"]=1
                problem="$root/problems/$value"
                [[ -d $problem && ! -L $problem && ! -L "$root/problems" ]] ||
                    contest_error "Missing problem directory problems/$value."
                if [[ -z $task || $task == "$value" ]]; then
                    selected+=("$value")
                fi
                ;;
            logo|flags)
                local source="$root/$value"
                [[ $(realpath -e -- "$source") == "$source" ]] ||
                    contest_error "Ranking asset must exist inside the checkout: $value"
                if [[ $kind == logo ]]; then
                    [[ -f $source ]] || contest_error "Expected a logo file: $value"
                    cp -- "$source" "$work/logo.png"
                else
                    [[ -d $source ]] || contest_error "Expected a flags directory: $value"
                    cp -R -- "$source" "$work/flags"
                fi
                ;;
        esac
    done < "$work/manifest"
    if [[ -n $task && ${#selected[@]} == 0 ]]; then
        contest_error "Task $task is absent from contest.yaml."
    fi
    for problem in "$root"/problems/*/; do
        [[ -d $problem ]] || continue
        problem=${problem%/}
        problem=${problem##*/}
        if [[ ! ${listed[$problem]+listed} ]]; then
            printf 'Warning: unlisted problem directory problems/%s\n' "$problem" >&2
        fi
    done
    for value in "${selected[@]}"; do
        "$scripts/check_problem.sh" "$root/problems/$value" "$work/packages/$value.zip" >&2
    done
    local -a members=(contest.yaml packages)
    [[ ! -f "$work/logo.png" ]] || members+=(logo.png)
    [[ ! -d "$work/flags" ]] || members+=(flags)
    tar -C "$work" -cf "$work/bundle.tar" -- "${members[@]}"
}

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    [[ $# == 0 ]] || contest_error 'Usage: check_contest.sh'
    contest_setup
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    contest_bundle
    contest_cms check "$branch" < "$work/bundle.tar"
fi
