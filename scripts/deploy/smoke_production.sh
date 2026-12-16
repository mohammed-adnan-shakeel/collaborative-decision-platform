#!/usr/bin/env bash
set -euo pipefail

API="${API:-https://api.decisions.adnanshakeel.dev}"
WEB="${WEB:-https://decisions.adnanshakeel.dev}"

fail() { echo "✗ $1"; exit 1; }
pass() { echo "✓ $1"; }

curl -sf "${API}/healthz" >/dev/null || fail "healthz"
pass "healthz"
curl -sf "${API}/readyz"  >/dev/null || fail "readyz"
pass "readyz"

HDRS=$(curl -sD - -o /dev/null "${API}/healthz")
echo "$HDRS" | grep -qi "x-content-type-options: nosniff" || fail "missing nosniff"
echo "$HDRS" | grep -qi "x-frame-options: deny"        || fail "missing X-Frame-Options"
echo "$HDRS" | grep -qi "referrer-policy:"             || fail "missing Referrer-Policy"
echo "$HDRS" | grep -qi "strict-transport-security:"   || fail "missing HSTS"
pass "security headers"

curl -s -o /dev/null -w "%{http_code}" "${API}/api/v1/public/decisions/not-a-real-slug" | grep -q "^404$" || fail "public unknown slug"
pass "public 404"

curl -sf "${WEB}" | grep -q "<title>CDAP" || fail "frontend html"
pass "frontend loads"

code=$(curl -s -o /dev/null -w "%{http_code}" "${API}/api/v1/test/last-email?to=x@y.z")
[[ "$code" == "404" ]] || fail "test endpoint returned ${code} in production"
pass "test endpoints disabled"

echo "✓ Production smoke passed"
