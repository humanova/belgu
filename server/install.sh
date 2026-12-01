#!/usr/bin/env bash
# Set up https://belgu.org on the VPS (nginx behind the Cloudflare proxy). Run on the server:
#
#     sudo bash ~/belgu-server/install.sh
#
# 1. gets a Let's Encrypt certificate for belgu.org and www.belgu.org (webroot challenge, so renewals keep working
#    behind the proxy), using a temporary port-80-only site if there is no certificate yet;
# 2. installs belgu.org.conf as the nginx site, checks it with nginx -t, and reloads nginx;
# 3. creates the web root, /var/www/belgu, owned by the deploying user (deploy.sh fills it).
# Safe to run again. On a failed nginx check the previous files are put back and nothing is reloaded.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
AVAIL=/etc/nginx/sites-available/belgu.org
ENABLED=/etc/nginx/sites-enabled/belgu.org
WEBROOT=/var/www/letsencrypt
CERT=/etc/letsencrypt/live/belgu.org/fullchain.pem
WEB=/var/www/belgu
OWNER="${SUDO_USER:-humanova}"

[ "$(id -u)" = 0 ] || { echo "run with sudo"; exit 1; }
for h in belgu.org www.belgu.org; do
  getent hosts "$h" >/dev/null || { echo "$h does not resolve yet: add its DNS record in Cloudflare first"; exit 1; }
done
[ -f /etc/nginx/snippets/cloudflare-realip.conf ] || { echo "missing /etc/nginx/snippets/cloudflare-realip.conf"; exit 1; }

if [ ! -d "$WEB" ]; then
  echo "== new web root $WEB (owner $OWNER)"
  mkdir -p "$WEB"
  chown -R "$OWNER:$OWNER" "$WEB"
fi

backup=""
[ -f "$AVAIL" ] && { backup="$(mktemp)"; cp "$AVAIL" "$backup"; }

install_site() {   # $1 = config file; restores the previous one if nginx rejects it
  cp "$1" "$AVAIL"
  ln -sf "$AVAIL" "$ENABLED"
  if ! nginx -t; then
    if [ -n "$backup" ]; then cp "$backup" "$AVAIL"; else rm -f "$AVAIL" "$ENABLED"; fi
    echo "nginx rejected $1; previous belgu.org site restored, nothing reloaded"
    exit 1
  fi
  systemctl reload nginx
}

mkdir -p "$WEBROOT"
if [ ! -f "$CERT" ]; then
  echo "== no certificate yet: temporary port-80 site, then certbot"
  tmp="$(mktemp)"
  awk '/^server \{/{n++} n==1' "$HERE/belgu.org.conf" > "$tmp"      # only the first (port 80) server block
  install_site "$tmp"
  certbot certonly --webroot -w "$WEBROOT" -d belgu.org -d www.belgu.org \
    --non-interactive --keep-until-expiring --deploy-hook "systemctl reload nginx"
fi

echo "== installing belgu.org site"
install_site "$HERE/belgu.org.conf"

echo "== check from the server itself"
curl -sS -o /dev/null -w "https://belgu.org/          %{http_code}\n" --resolve belgu.org:443:127.0.0.1 https://belgu.org/
curl -sS -o /dev/null -w "https://belgu.org/img/bbaw/ %{http_code} (must be 404)\n" --resolve belgu.org:443:127.0.0.1 https://belgu.org/img/bbaw/x.jpg
curl -sS -o /dev/null -w "https://www.belgu.org/      %{http_code} -> %{redirect_url}\n" --resolve www.belgu.org:443:127.0.0.1 https://www.belgu.org/
echo "done."
