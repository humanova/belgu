#!/usr/bin/env bash
# Build the public edition and copy it to the VPS (nginx serves it at https://belgu.org via Cloudflare, see server/).
# Run from anywhere; needs the corpus checkout one level up (../corpus, ../raw) and SSH access.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
HOST="${KAM_HOST:-$(head -1 "$HERE/.deploy-host" 2>/dev/null || true)}"     # the origin address is kept out of the repo
[ -n "$HOST" ] || { echo "set KAM_HOST or put the server address in $HERE/.deploy-host"; exit 1; }
KEY="${KAM_KEY:-$HOME/.ssh/vps_agent}"
DEST="${KAM_DEST:-/var/www/belgu/}"
cd "$ROOT"
uv run --with-requirements site/requirements.txt python site/build/build.py --public     # Pillow: link-preview cards
# Never ship the Turfan Archive images (left over from a non-public build) or source maps of raw paths.
rsync -az --delete --delete-excluded \
  --exclude 'img/bbaw/' --exclude 'img/thumb/bbaw/' \
  -e "ssh -i $KEY -o BatchMode=yes" \
  "$HERE/dist/" "$HOST:$DEST"
echo "deployed to $HOST:$DEST"

# Cloudflare keeps pages at its edge for up to a week (see server/belgu.org.conf), so empty its cache after each upload.
# The token file (two lines: CF_ZONE_ID=<belgu.org zone id> and CF_API_TOKEN=<token with Zone › Cache Purge>) lives on
# the server at ~/.config/kam/cloudflare; the purge runs there, so the token never leaves it.
if ssh -i "$KEY" -o BatchMode=yes "$HOST" 'bash -s' <<'PURGE'
CF=~/.config/kam/cloudflare
[ -f "$CF" ] || { echo "WARNING: no $CF on the server, Cloudflare cache not purged; visitors may see the old pages for up to a week" >&2; exit 1; }
ZONE="$(sed -n 's/^[[:space:]]*CF_ZONE_ID[[:space:]]*=[[:space:]]*//p' "$CF" | tr -d "\"' \r" | head -1)"
TOKEN="$(sed -n 's/^[[:space:]]*CF_API_TOKEN[[:space:]]*=[[:space:]]*//p' "$CF" | tr -d "\"' \r" | head -1)"
curl -fsS -X POST "https://api.cloudflare.com/client/v4/zones/$ZONE/purge_cache" \
  -H @<(printf 'Authorization: Bearer %s\n' "$TOKEN") -H "Content-Type: application/json" \
  --data '{"purge_everything":true}' | grep -q '"success":true'
PURGE
then
  echo "Cloudflare cache purged"
else
  echo "WARNING: Cloudflare cache purge failed; visitors may see the old pages for up to a week (purge in the dashboard)" >&2
fi
