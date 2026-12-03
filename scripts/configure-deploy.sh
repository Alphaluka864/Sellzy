#!/usr/bin/env sh
# Points the frontend's /api proxy (Vercel and Netlify configs) at your deployed API.
# Usage: scripts/configure-deploy.sh https://sellzy-api.onrender.com
set -eu
[ $# -eq 1 ] || { echo "usage: scripts/configure-deploy.sh https://your-api-host"; exit 1; }
case "$1" in https://*) ;; *) echo "The API address must start with https://"; exit 1 ;; esac
HOST="${1%/}"; HOST="${HOST#https://}"
case "$HOST" in */*|"") echo "Give only the host, for example https://sellzy-api.onrender.com (no path)"; exit 1 ;; esac
for f in frontend/vercel.json frontend/netlify.toml; do
  grep -q "YOUR-API-HOST\|$HOST" "$f" || { echo "$f does not contain the placeholder or the host"; exit 1; }
  sed "s#YOUR-API-HOST#$HOST#g" "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
echo "Done. /api now proxies to https://$HOST. Commit frontend/vercel.json and frontend/netlify.toml, then deploy."
