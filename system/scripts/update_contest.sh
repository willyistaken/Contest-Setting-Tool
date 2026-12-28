#!/usr/bin/env bash
source "$(dirname -- "${BASH_SOURCE[0]}")/check_contest.sh"

task_args=()
if [[ $# == 2 && $1 == --task && $2 =~ ^[A-Za-z0-9_-]+$ ]]; then
    task_args=(--task "$2")
elif [[ $# != 0 ]]; then
    contest_error 'Usage: update_contest.sh [--task CODE]'
fi

contest_setup
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
contest_bundle "${task_args[1]:-}"
if contest_cms update "$branch" "${task_args[@]}" < "$work/bundle.tar"; then
    exit 0
else
    status=$?
fi
[[ $status == 3 ]] || exit "$status"
printf 'The contest has ended. Apply these changes? Type yes to continue: ' >&2
read -r answer </dev/tty || contest_error 'Confirmation requires a terminal.'
[[ $answer == yes ]] || contest_error 'Update cancelled.'
contest_cms update "$branch" "${task_args[@]}" --confirm-ended < "$work/bundle.tar"
