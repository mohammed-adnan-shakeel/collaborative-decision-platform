#!/usr/bin/env bash
# Idempotent AWS Secrets Manager provisioning for CDAP.
set -euo pipefail

REGION="${AWS_REGION:-ap-south-1}"

upsert_secret() {
  local name="$1" value="$2"
  if aws secretsmanager describe-secret --secret-id "${name}" --region "${REGION}" >/dev/null 2>&1; then
    echo "▶ Updating ${name}"
    aws secretsmanager put-secret-value --secret-id "${name}" --secret-string "${value}" --region "${REGION}" >/dev/null
  else
    echo "▶ Creating ${name}"
    aws secretsmanager create-secret --name "${name}" --secret-string "${value}" --region "${REGION}" >/dev/null
  fi
}

: "${PROD_DATABASE_URL:?set PROD_DATABASE_URL (postgresql+asyncpg://cdap_app:...)}"
: "${PROD_DATABASE_URL_MIGRATIONS:?set PROD_DATABASE_URL_MIGRATIONS (postgresql+asyncpg://postgres:...)}"
: "${PROD_GOOGLE_CLIENT_ID:?set PROD_GOOGLE_CLIENT_ID}"
: "${PROD_GOOGLE_CLIENT_SECRET:?set PROD_GOOGLE_CLIENT_SECRET}"
: "${PROD_TURNSTILE_SECRET:?set PROD_TURNSTILE_SECRET}"
: "${PROD_RESEND_API_KEY:?set PROD_RESEND_API_KEY}"

upsert_secret cdap/database-url            "${PROD_DATABASE_URL}"
upsert_secret cdap/database-url-migrations "${PROD_DATABASE_URL_MIGRATIONS}"
upsert_secret cdap/google-client-id        "${PROD_GOOGLE_CLIENT_ID}"
upsert_secret cdap/google-client-secret    "${PROD_GOOGLE_CLIENT_SECRET}"
upsert_secret cdap/turnstile-secret        "${PROD_TURNSTILE_SECRET}"
upsert_secret cdap/resend-api-key          "${PROD_RESEND_API_KEY}"

for name in cdap/jwt-secret cdap/otp-pepper; do
  if ! aws secretsmanager describe-secret --secret-id "${name}" --region "${REGION}" >/dev/null 2>&1; then
    echo "▶ Generating ${name}"
    aws secretsmanager create-secret \
      --name "${name}" \
      --secret-string "$(openssl rand -base64 48 | tr -d '\n')" \
      --region "${REGION}" >/dev/null
  else
    echo "✓ ${name} already exists — skipping rotation"
  fi
done

echo "✓ AWS Secrets Manager provisioning complete"