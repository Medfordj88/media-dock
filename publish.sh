#!/usr/bin/env bash
# Run once on your own computer, from the extracted media-dock directory.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
OWNER=Medfordj88
REPO=media-dock
VISIBILITY="${1:---private}"
if [[ "$VISIBILITY" != "--private" && "$VISIBILITY" != "--public" ]]; then
  echo "Usage: bash publish.sh [--private|--public]" >&2
  exit 2
fi
for command in git gh python3; do
  if ! command -v "$command" >/dev/null; then
    echo "Missing $command. On Ubuntu: sudo apt install git gh" >&2
    exit 1
  fi
done
if ! gh auth status -h github.com >/dev/null 2>&1; then
  echo 'Please sign in using: gh auth login'
  exit 1
fi
IDENTITY="$(gh api user --jq .login)"
if [[ "${IDENTITY,,}" != "${OWNER,,}" ]]; then
  echo "GitHub CLI is signed in as $IDENTITY, but this package targets $OWNER." >&2
  exit 1
fi
VERSION="$(python3 -c 'from version import VERSION; print(VERSION)')"
if [[ ! -d .git ]]; then
  git init -b main
fi
git add -A
git diff --cached --quiet || git commit -m "Media Dock $VERSION: launcher, VPN flow, Conky and OTA updater"
if ! gh repo view "$OWNER/$REPO" >/dev/null 2>&1; then
  echo "Creating $OWNER/$REPO ($VISIBILITY)."
  gh repo create "$OWNER/$REPO" "$VISIBILITY" --source=. --remote=origin --push
else
  if ! git remote get-url origin >/dev/null 2>&1; then
    git remote add origin "https://github.com/$OWNER/$REPO.git"
  fi
  git push -u origin main
fi
TAG="v$VERSION"
if git rev-parse -q --verify "refs/tags/$TAG" >/dev/null; then
  echo "Tag $TAG already exists locally; not overwriting an existing release." >&2
else
  git tag -a "$TAG" -m "Media Dock $VERSION"
fi
git push origin "$TAG"
echo "Source pushed to https://github.com/$OWNER/$REPO"
echo 'GitHub Actions will test and package the tagged release.'
echo "OTA can be checked with: python3 ~/.local/share/media-dock/updater.py --check"
if [[ "$VISIBILITY" == '--private' ]]; then
  echo 'Private repo: keep gh auth login active on every computer using OTA.'
fi
