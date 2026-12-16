#!/usr/bin/env sh

# Before deploying, restrict the Gemini API key in Google Cloud Console.
set -eu

PROJECT_ID="${1:?Usage: deploy/deploy.sh PROJECT_ID [REGION]}"
REGION="${2:-asia-south1}"
SERVICE_NAME="${SERVICE_NAME:-kheti-sathi}"

if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi

SECRET_ARGS=""
if gcloud secrets describe kheti-google-api-key --project "$PROJECT_ID" >/dev/null 2>&1; then
  SECRET_ARGS="${SECRET_ARGS}GOOGLE_API_KEY=kheti-google-api-key:latest,"
else
  ENV_ARGS="${ENV_ARGS:-}GOOGLE_API_KEY=${GOOGLE_API_KEY:-},"
fi

if gcloud secrets describe whatsapp-token --project "$PROJECT_ID" >/dev/null 2>&1; then
  SECRET_ARGS="${SECRET_ARGS}WHATSAPP_TOKEN=whatsapp-token:latest,"
else
  ENV_ARGS="${ENV_ARGS:-}WHATSAPP_TOKEN=${WHATSAPP_TOKEN:-},"
fi

if gcloud secrets describe whatsapp-phone-number-id --project "$PROJECT_ID" >/dev/null 2>&1; then
  SECRET_ARGS="${SECRET_ARGS}WHATSAPP_PHONE_NUMBER_ID=whatsapp-phone-number-id:latest,"
else
  ENV_ARGS="${ENV_ARGS:-}WHATSAPP_PHONE_NUMBER_ID=${WHATSAPP_PHONE_NUMBER_ID:-},"
fi

if gcloud secrets describe whatsapp-verify-token --project "$PROJECT_ID" >/dev/null 2>&1; then
  SECRET_ARGS="${SECRET_ARGS}WHATSAPP_VERIFY_TOKEN=whatsapp-verify-token:latest"
else
  ENV_ARGS="${ENV_ARGS:-}WHATSAPP_VERIFY_TOKEN=${WHATSAPP_VERIFY_TOKEN:-},"
fi

ENV_ARGS="${ENV_ARGS:-}${ENV_ARGS:+,}MODEL_MODE=${MODEL_MODE:-gemini},USE_MOCKS=${USE_MOCKS:-true},OLLAMA_API_BASE=${OLLAMA_API_BASE:-http://localhost:11434},OLLAMA_MODEL=${OLLAMA_MODEL:-qwen2.5:7b},MORNING_ALERT_TIME=${MORNING_ALERT_TIME:-06:30},TIMEZONE=${TIMEZONE:-Asia/Kathmandu}"

if [ -n "$SECRET_ARGS" ]; then
  gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --port 8080 \
  --max-instances 1 \
  --memory 1Gi \
  --allow-unauthenticated \
  --set-env-vars "$ENV_ARGS" \
  --set-secrets "$SECRET_ARGS"
else
  gcloud run deploy "$SERVICE_NAME" \
  --source . \
  --project "$PROJECT_ID" \
  --region "$REGION" \
  --port 8080 \
  --max-instances 1 \
  --memory 1Gi \
  --allow-unauthenticated \
  --set-env-vars "$ENV_ARGS"
fi
