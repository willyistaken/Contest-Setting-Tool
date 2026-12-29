#!/usr/bin/env bash
# Stage the upstream tooling changes between two pinned commits on a review branch.
# Never commits or pushes. See
# https://github.com/willyistaken/Contest-Setting-Tool/wiki/Updating-the-template
set -euo pipefail

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }

[[ $# == 3 ]] || die "usage: $0 UPSTREAM_URL_OR_REMOTE OLD_SHA NEW_SHA"
upstream=$1 old=$2 new=$3
for sha in "$old" "$new"; do
    [[ $sha =~ ^[0-9a-f]{40}$ ]] || die "not a full 40-character commit SHA: $sha"
done

cd "$(git rev-parse --show-toplevel)"
[[ -z $(git status --porcelain --untracked-files=no) ]] || die "commit or stash your changes first"
branch=update/template-${new:0:12}
git show-ref --verify --quiet refs/heads/main || die "no local main branch"
! git show-ref --verify --quiet "refs/heads/$branch" || die "branch $branch already exists"
start=$(git symbolic-ref --quiet --short HEAD || git rev-parse HEAD)

git fetch --quiet --no-tags -- "$upstream" "$old" "$new"

# Tooling only: contest data, problems, secrets and CODEOWNERS stay local.
paths=(
    .github system templates examples .gitignore
    ':(exclude).github/CODEOWNERS'
    ':(exclude)system/certs'
    ':(exclude,glob)**/.env'
    ':(exclude,glob)**/*.pem'
    ':(exclude,glob)**/*.key'
    ':(exclude,glob)**/*.p12'
    ':(exclude,glob)**/*.pfx'
)
patch=$(mktemp)
trap 'rm -f "$patch"' EXIT
git diff --binary --full-index --no-renames --no-ext-diff --no-textconv \
    --src-prefix=a/ --dst-prefix=b/ "$old" "$new" -- "${paths[@]}" >"$patch"
if [[ ! -s $patch ]]; then
    echo "No tooling changes between these commits."
    exit 0
fi

git switch --quiet -c "$branch" main
# --3way keeps local edits (including your OWNER/REPO in workflows) or reports a conflict.
if ! git apply --3way --index --whitespace=nowarn "$patch"; then
    if [[ -n $(git ls-files --unmerged) ]]; then
        die "conflicts on $branch: resolve them and 'git add', or abandon with
  git reset --hard && git checkout $start && git branch -D $branch"
    fi
    git checkout --quiet "$start"
    git branch --quiet -d "$branch"
    die "patch could not be applied (see above); nothing changed"
fi

cat <<MSG
Staged on $branch (not committed, not pushed).
Review 'git diff --cached', especially OWNER/REPO in .github/workflows/, then commit with:
  git commit -m "Update template tooling" -m "Template-Upstream: $new"
MSG
