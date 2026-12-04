#!/usr/bin/env bash
# Generate QuestLog's changelog from git history, grouping Conventional Commits (feat, fix, docs, ...) by type under
# each release tag (v*). Commits that don't follow the convention are listed under "Other changes".
#
# Usage:
#   .github/scripts/changelog.sh                          the whole changelog (CHANGELOG.md is generated with this)
#   .github/scripts/changelog.sh --next v1.0.0-RELEASE    also list commits after the last tag under that name
#   .github/scripts/changelog.sh --tag v1.0.0-RELEASE     only that release's section (used for GitHub Release notes)
#
# Regenerate the committed file with:  .github/scripts/changelog.sh > CHANGELOG.md
# Needs the full history and tags (actions/checkout with fetch-depth: 0).

set -euo pipefail

if [ "${BASH_VERSINFO[0]}" -lt 4 ]; then
  echo "This script needs bash 4 or newer (macOS ships 3.2: brew install bash)." >&2
  exit 1
fi

only_tag=""
next_name=""
while [ $# -gt 0 ]; do
  case "$1" in
    --tag) only_tag=$2; shift 2 ;;
    --next) next_name=$2; shift 2 ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

# Conventional Commit types, in the order they're shown, with their headings.
types=(feat fix perf refactor docs test build ci style chore revert)
declare -A headings=(
  [feat]="Features" [fix]="Bug fixes" [perf]="Performance" [refactor]="Refactoring" [docs]="Documentation"
  [test]="Tests" [build]="Build and dependencies" [ci]="CI/CD" [style]="Code style" [chore]="Maintenance"
  [revert]="Reverts"
)
pattern='^(feat|fix|perf|refactor|docs|test|build|ci|style|chore|revert)(\(([^)]*)\))?(!)?: (.*)$'

# Print one release's section: commits in <range>, grouped by type.
section() {
  local title=$1 range=$2 date=$3
  local -A groups=()
  local other="" hash subject type scope line

  while IFS=$'\t' read -r hash subject; do
    [ -n "$hash" ] || continue
    if [[ $subject =~ $pattern ]]; then
      type=${BASH_REMATCH[1]}
      scope=${BASH_REMATCH[3]}
      line="- ${scope:+**${scope}:** }${BASH_REMATCH[5]}${BASH_REMATCH[4]:+ (breaking)} (\`${hash}\`)"
      groups[$type]+="${line}"$'\n'
    else
      other+="- ${subject} (\`${hash}\`)"$'\n'
    fi
  done < <(git log --no-merges --format='%h%x09%s' "$range")

  echo "## ${title}${date:+ — ${date}}"
  echo
  for type in "${types[@]}"; do
    if [ -n "${groups[$type]:-}" ]; then
      echo "### ${headings[$type]}"
      echo
      printf '%s\n' "${groups[$type]}"
    fi
  done
  if [ -n "$other" ]; then
    echo "### Other changes"
    echo
    printf '%s\n' "$other"
  fi
}

mapfile -t tags < <(git tag -l 'v*' --sort=creatordate)

if [ -n "$only_tag" ]; then
  previous=""
  for t in "${tags[@]}"; do
    [ "$t" = "$only_tag" ] && break
    previous=$t
  done
  section "$only_tag" "${previous:+${previous}..}${only_tag}" "$(git log -1 --format=%cs "$only_tag")"
  exit 0
fi

echo "# Changelog"
echo
echo "All notable changes to QuestLog, grouped by release. Generated from commit messages by"
echo "\`.github/scripts/changelog.sh\`; don't edit by hand. Each release's notes on GitHub come from the same script."
echo

# Newest first.
last=${tags[${#tags[@]}-1]:-}
if [ -n "$next_name" ] && [ -n "$(git log --no-merges --format=%h "${last:+${last}..}HEAD")" ]; then
  section "$next_name" "${last:+${last}..}HEAD" ""
fi
for ((i = ${#tags[@]} - 1; i >= 0; i--)); do
  tag=${tags[$i]}
  if [ "$i" -gt 0 ]; then range="${tags[$i-1]}..${tag}"; else range=$tag; fi
  section "$tag" "$range" "$(git log -1 --format=%cs "$tag")"
done
