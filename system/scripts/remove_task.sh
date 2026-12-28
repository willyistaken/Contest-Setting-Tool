#!/usr/bin/env bash
source "$(dirname -- "${BASH_SOURCE[0]}")/check_contest.sh"

[[ $# == 1 && $1 =~ ^[A-Za-z0-9_-]+$ ]] || contest_error 'Usage: remove_task.sh CODE'
contest_setup
code=$1
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
tar -C "$root" -cf "$work/manifest.tar" contest.yaml
details=$(contest_cms remove "$branch" --task "$code" < "$work/manifest.tar")
read -r id count <<< "$details"
printf 'Removing %s from %s permanently deletes its datasets and %s submission(s).\n' \
    "$code" "${branch#contest/}" "$count" >&2
printf 'Type the task code to confirm: ' >&2
read -r answer </dev/tty || contest_error 'Confirmation requires a terminal.'
[[ $answer == "$code" ]] || contest_error 'Removal cancelled.'
contest_cms remove "$branch" --task "$code" --remove-id "$id" --submission-count "$count" < "$work/manifest.tar"
