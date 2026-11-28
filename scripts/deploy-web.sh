#!/usr/bin/env bash
# Deploy the web app to Cloud Run. API_URL and the WS URL are baked in at build time.
set -euo pipefail

PROJECT="${GCP_PROJECT:?set GCP_PROJECT}"
REGION="${GCP_REGION:-europe-west1}"
SERVICE="${SERVICE:-ticketanic-web}"
API_SERVICE="${API_SERVICE:-ticketanic-api}"

API_URL="${API_URL:-$(gcloud run services describe "$API_SERVICE" --project "$PROJECT" --region "$REGION" --format='value(status.url)')}"
WS_URL="${NEXT_PUBLIC_API_WS_URL:-${API_URL/https:/wss:}}"

build_env=web/deploy.env  # `.env.*` is gitignored and was dropped from the gcloud upload
trap 'rm -f "$build_env"' EXIT
printf 'API_URL=%s\nNEXT_PUBLIC_API_WS_URL=%s\n' "$API_URL" "$WS_URL" >"$build_env"

gcloud run deploy "$SERVICE" --source web --project "$PROJECT" --region "$REGION" \
  --port 3000 --allow-unauthenticated --min-instances 1 --max-instances 2 --memory 512Mi \
  --set-env-vars "API_URL=$API_URL,NEXT_PUBLIC_API_WS_URL=$WS_URL" --quiet

WEB_URL=$(gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" --format='value(status.url)')
echo "web: $WEB_URL  (set WEB_ORIGIN=$WEB_URL for the API, then make deploy-api)"
