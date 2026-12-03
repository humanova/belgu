#!/usr/bin/env bash
# Build the public edition and copy dist/ to a static host with rsync.
# Run from anywhere; needs the corpus checkout one level up (../corpus, ../raw).
#
# Settings come from the environment or from site/.deploy.env (git-ignored; sourced as bash):
#   DEPLOY_TARGET   where dist/ goes: an rsync destination such as user@host:/var/www/belgu/ or a local folder
#   DEPLOY_SSH      the ssh command rsync uses for a remote target (default: ssh)
#   after_deploy    optional bash function run after the copy, for host-specific steps such as emptying a CDN cache
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
[ -f "$HERE/.deploy.env" ] && . "$HERE/.deploy.env"
[ -n "${DEPLOY_TARGET:-}" ] || { echo "set DEPLOY_TARGET (e.g. user@host:/var/www/belgu/) or put it in $HERE/.deploy.env"; exit 1; }
cd "$ROOT"
uv run --with-requirements site/requirements.txt python site/build/build.py --public     # Pillow: link-preview cards
# Never ship the Turfan Archive images (left over from a non-public build).
rsync -az --delete --delete-excluded \
  --exclude 'img/bbaw/' --exclude 'img/thumb/bbaw/' \
  -e "${DEPLOY_SSH:-ssh}" \
  "$HERE/dist/" "$DEPLOY_TARGET"
echo "deployed to $DEPLOY_TARGET"
if declare -F after_deploy >/dev/null; then after_deploy; fi
