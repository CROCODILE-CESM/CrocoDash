#!/usr/bin/env bash
# Put a built site into one folder of the gh-pages branch, or delete that folder.
#   publish_gh_pages.sh <folder> <built_dir>   # gh-pages/<folder> becomes a copy of <built_dir>
#   publish_gh_pages.sh <folder>               # gh-pages/<folder> is deleted
# Several docs runs can push at once, so a rejected push starts again from the new gh-pages.
# Needs GH_TOKEN and GITHUB_REPOSITORY (GitHub Actions sets the second).
set -euo pipefail
folder=$1
built=${2:+$(realpath "$2")}
if [[ -z "$folder" || "$folder" == */* || "$folder" == .* ]]; then
  echo "Not a gh-pages folder name: '$folder'"
  exit 1
fi

work=$(mktemp -d)
git clone --quiet --depth 1 --branch gh-pages --filter=blob:none --sparse \
  "https://x-access-token:${GH_TOKEN}@github.com/${GITHUB_REPOSITORY}.git" "$work"
cd "$work"
git sparse-checkout set "$folder"  # only this folder is downloaded
git config user.name github-actions
git config user.email github-actions@github.com

for attempt in 1 2 3 4 5; do
  git fetch --quiet --depth 1 origin gh-pages
  git reset --quiet --hard FETCH_HEAD
  rm -rf "$folder"
  if [[ -n "$built" ]]; then
    cp -r "$built" "$folder"
    message="Publish $folder"
  else
    message="Remove $folder"
  fi
  git add -A -- "$folder"
  if git diff --cached --quiet; then
    echo "gh-pages/$folder needs no change"
    exit 0
  fi
  git commit --quiet -m "$message from ${GITHUB_SHA:-local}"
  if git push --quiet origin HEAD:gh-pages; then
    echo "$message: done"
    exit 0
  fi
  echo "Push rejected (attempt $attempt), retrying"
  sleep $((attempt * 5))
done
exit 1
