#!/usr/bin/env bash
# Build, push to Amazon ECR, and deploy/update AWS App Runner for api.decisions.adnanshakeel.dev.
# Usage: ./scripts/deploy/aws/deploy_backend.sh <git-sha>
set -euo pipefail

GIT_SHA="${1:?usage: deploy_backend.sh <git-sha>}"
REGION="${AWS_REGION:-ap-south-1}"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
REPO="cdap-backend"
ECR_URI="${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com/${REPO}"
IMAGE="${ECR_URI}:${GIT_SHA}"
SERVICE_NAME="cdap-backend"
ACCESS_ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/cdap-apprunner-ecr-role"
INSTANCE_ROLE_ARN="arn:aws:iam::${ACCOUNT_ID}:role/cdap-apprunner-instance-role"

echo "▶ Ensure ECR repository exists"
aws ecr describe-repositories --repository-names "${REPO}" --region "${REGION}" >/dev/null 2>&1 || \
  aws ecr create-repository --repository-name "${REPO}" --region "${REGION}" >/dev/null

echo "▶ Build & push ${IMAGE}"
aws ecr get-login-password --region "${REGION}" | docker login --username AWS --password-stdin "${ACCOUNT_ID}.dkr.ecr.${REGION}.amazonaws.com"
docker build -f backend/Dockerfile -t "${IMAGE}" backend/
docker push "${IMAGE}"

secret_arn() {
  aws secretsmanager describe-secret --secret-id "$1" --region "${REGION}" --query ARN --output text
}

cat > /tmp/apprunner-source.json <<JSON
{
  "AuthenticationConfiguration": {
    "AccessRoleArn": "${ACCESS_ROLE_ARN}"
  },
  "AutoDeploymentsEnabled": false,
  "ImageRepository": {
    "ImageIdentifier": "${IMAGE}",
    "ImageRepositoryType": "ECR",
    "ImageConfiguration": {
      "Port": "8080",
      "RuntimeEnvironmentVariables": {
        "CDAP_ENVIRONMENT": "production",
        "CDAP_DEBUG": "false",
        "CDAP_LOG_LEVEL": "INFO",
        "CDAP_FRONTEND_ORIGIN": "https://decisions.adnanshakeel.dev",
        "CDAP_COOKIE_SECURE": "true",
        "CDAP_COOKIE_DOMAIN": ".adnanshakeel.dev",
        "CDAP_GOOGLE_ENABLED": "true",
        "CDAP_GOOGLE_REDIRECT_URI": "https://api.decisions.adnanshakeel.dev/api/v1/auth/google/callback",
        "CDAP_TURNSTILE_ENABLED": "true",
        "CDAP_TURNSTILE_LOGIN_REQUIRED": "false",
        "CDAP_EMAIL_PROVIDER": "resend",
        "CDAP_EMAIL_FROM": "no-reply@decisions.adnanshakeel.dev",
        "CDAP_TRUSTED_PROXIES": "10.0.0.0/8"
      },
      "RuntimeEnvironmentSecrets": {
        "CDAP_JWT_SECRET": "$(secret_arn cdap/jwt-secret)",
        "CDAP_OTP_PEPPER": "$(secret_arn cdap/otp-pepper)",
        "CDAP_DATABASE_URL": "$(secret_arn cdap/database-url)",
        "CDAP_GOOGLE_CLIENT_ID": "$(secret_arn cdap/google-client-id)",
        "CDAP_GOOGLE_CLIENT_SECRET": "$(secret_arn cdap/google-client-secret)",
        "CDAP_TURNSTILE_SECRET": "$(secret_arn cdap/turnstile-secret)",
        "CDAP_RESEND_API_KEY": "$(secret_arn cdap/resend-api-key)"
      }
    }
  }
}
JSON

SERVICE_ARN=$(aws apprunner list-services --region "${REGION}" --query "ServiceSummaryList[?ServiceName=='${SERVICE_NAME}'].ServiceArn" --output text)

if [[ -z "${SERVICE_ARN}" ]]; then
  echo "▶ Creating App Runner service ${SERVICE_NAME}"
  aws apprunner create-service \
    --service-name "${SERVICE_NAME}" \
    --region "${REGION}" \
    --source-configuration file:///tmp/apprunner-source.json \
    --instance-configuration "{\"Cpu\":\"0.25 vCPU\",\"Memory\":\"0.5 GB\",\"InstanceRoleArn\":\"${INSTANCE_ROLE_ARN}\"}" \
    --health-check-configuration '{"Protocol":"HTTP","Path":"/healthz","Interval":10,"Timeout":5,"HealthyThreshold":1,"UnhealthyThreshold":5}' >/dev/null
else
  echo "▶ Updating App Runner service ${SERVICE_NAME}"
  aws apprunner update-service \
    --service-arn "${SERVICE_ARN}" \
    --region "${REGION}" \
    --source-configuration file:///tmp/apprunner-source.json >/dev/null
fi

echo "✓ App Runner deployment triggered for ${IMAGE}"