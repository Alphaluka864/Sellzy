#!/usr/bin/env sh
# Checks a live deployment from the outside. Usage: scripts/verify-deployment.sh https://your-site.vercel.app
set -u
SITE="${1:-}"; [ -n "$SITE" ] || { echo "usage: scripts/verify-deployment.sh https://your-site"; exit 1; }
SITE="${SITE%/}"; FAIL=0
check() { if [ "$2" = "yes" ]; then echo "PASS  $1"; else echo "FAIL  $1"; FAIL=1; fi; }
has() { printf '%s' "$1" | grep -qi "$2" && echo yes || echo no; }

H=$(curl -sS -D - -o /dev/null "$SITE/") || { echo "Cannot reach $SITE"; exit 1; }
check "site is served over HTTPS"                        "$(case "$SITE" in https://*) echo yes;; *) echo no;; esac)"
check "app page has a Content-Security-Policy"           "$(has "$H" 'content-security-policy:')"
check "app page blocks framing (clickjacking)"           "$(has "$H" 'x-frame-options: deny')"
check "app page sends X-Content-Type-Options: nosniff"   "$(has "$H" 'x-content-type-options: nosniff')"
check "HTTPS is enforced (HSTS)"                         "$(has "$H" 'strict-transport-security:')"

A=$(curl -sS -D - "$SITE/api/health") || A=""
check "/api/health works THROUGH your site (proxy is configured)" "$(has "$A" '"status":"ok"')"
check "API responses are marked no-store (never cached)" "$(has "$A" 'cache-control: no-store')"
S=$(curl -sS -o /dev/null -w '%{http_code}' "$SITE/api/products/stock")
check "protected API answers 401 without a login"        "$([ "$S" = "401" ] && echo yes || echo no)"
D=$(curl -sS -o /dev/null -w '%{http_code}' "$SITE/api/openapi.json")
check "API documentation is not public"                  "$([ "$D" = "404" ] && echo yes || echo no)"
L=$(curl -sS -D - -o /dev/null -X POST -H 'content-type: application/json' -d '{"email":"nobody@example.com","password":"wrong-password"}' "$SITE/api/token")
check "login rejects a wrong password"                   "$(has "$L" ' 401')"
[ $FAIL -eq 0 ] && echo "All checks passed." || { echo "Some checks failed. See DEPLOYMENT.md > Troubleshooting."; exit 1; }
