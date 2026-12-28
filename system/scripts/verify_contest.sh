#!/usr/bin/env bash
source "$(dirname -- "${BASH_SOURCE[0]}")/check_contest.sh"

if [[ $# == 0 ]]; then
    exec "$(dirname -- "${BASH_SOURCE[0]}")/check_contest.sh"
fi
[[ $# == 3 && $1 == --cms ]] ||
    contest_error 'Usage: verify_contest.sh [--cms HIDDEN_USER REFERENCE_DIR]'
contest_setup
username=$2
references=$(realpath -e -- "$3")
[[ -f "$references/verification.yaml" && -d "$references/solutions" ]] ||
    contest_error 'The reference directory requires verification.yaml and solutions/.'

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
contest_bundle
contest_cms check "$branch" < "$work/bundle.tar"
tar -C "$work" -cf "$work/references.tar" contest.yaml packages \
    -C "$references" verification.yaml solutions
contest_cms verify "$branch" --username "$username" < "$work/references.tar"
