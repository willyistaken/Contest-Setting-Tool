#!/usr/bin/env bash
source "$(dirname -- "${BASH_SOURCE[0]}")/check_contest.sh"

[[ $# == 0 ]] || contest_error 'Usage: import_contest.sh'
contest_setup
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
contest_bundle
contest_cms import "$branch" < "$work/bundle.tar"
