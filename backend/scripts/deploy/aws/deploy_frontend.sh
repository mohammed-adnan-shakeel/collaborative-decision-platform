#!/usr/bin/env bash
# Build React SPA and sync to S3 + CloudFront for decisions.adnanshakeel.dev.
set -euo pipefail

: "${S3_BUCKET:?set S3_BUCKET (e.g. decisions.adnanshakeel.dev)}"
: "${CLOUDFRONT_DIST_ID:?set CLOUDFRONT_DIST_ID}"
: "${VITE_TURNSTILE_SITE_KEY:?set VITE_TURNSTILE_SITE_KEY}"

export VITE_API_BASE_URL="https://api.decisions.adnanshakeel.dev/api/v1"
export VITE_GOOGLE_ENABLED="true"

cd frontend
npm ci
npm run build

echo "▶ Syncing dist/ to s3://${S3_BUCKET}"
aws s3 sync dist/ "s3://${S3_BUCKET}" --delete \
  --cache-control "public,max-age=31536000,immutable" \
  --exclude "index.html"
aws s3 cp dist/index.html "s3://${S3_BUCKET}/index.html" \
  --cache-control "no-cache,no-store,must-revalidate"

echo "▶ Invalidating CloudFront cache"
aws cloudfront create-invalidation --distribution-id "${CLOUDFRONT_DIST_ID}" --paths "/index.html" "/" >/dev/null

echo "✓ Frontend deployed to https://decisions.adnanshakeel.dev"