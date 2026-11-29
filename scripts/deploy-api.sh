#!/usr/bin/env bash
# Deploy the API to Cloud Run. Secrets come from Secret Manager, never from this script.
set -euo pipefail

PROJECT="${GCP_PROJECT:?set GCP_PROJECT}"
REGION="${GCP_REGION:-europe-west1}"
SERVICE="${SERVICE:-ticketanic-api}"
ENV_FILE="${ENV_FILE:-.env}"

# Keys whose values live in Secret Manager (name = lowercase, dashes).
SECRET_KEYS=(GEMINI_API_KEY GRADIUM_API_KEY VONAGE_API_SECRET VONAGE_SIGNATURE_SECRET VONAGE_WEBHOOK_TOKEN
  SESSION_SECRET TAVILY_API_KEY CLICKHOUSE_PASSWORD STAFF_PASSWORD_HASH STAFF_PHONE DISPATCH_PHONES
  CHANNEL_WEBHOOK_SECRET DEMO_LOGIN_TOKEN)
SKIP_KEYS=(VONAGE_PRIVATE_KEY_PATH API_URL NEXT_PUBLIC_API_WS_URL PORT DATA_DIR)

is_in() { local k=$1; shift; for x in "$@"; do [[ $x == "$k" ]] && return 0; done; return 1; }
trim() { sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//'; }

RUNTIME_SA="$(gcloud projects describe "$PROJECT" --format='value(projectNumber)')-compute@developer.gserviceaccount.com"

put_secret() { # name, then value on stdin or --data-file args
  local name=$1; shift
  if gcloud secrets describe "$name" --project "$PROJECT" >/dev/null 2>&1; then
    gcloud secrets versions add "$name" --project "$PROJECT" "$@" >/dev/null
  else
    gcloud secrets create "$name" --project "$PROJECT" "$@" >/dev/null
    gcloud secrets add-iam-policy-binding "$name" --project "$PROJECT" \
      --member "serviceAccount:$RUNTIME_SA" --role roles/secretmanager.secretAccessor >/dev/null
  fi
}

tmp_env=$(mktemp)
# The data pack has no license, so it is never committed; real mode ships it in the image only.
pack_dir=api/datapack
trap 'rm -f "$tmp_env"; rm -rf "$pack_dir"' EXIT
secrets=()

while IFS= read -r line; do
  key=${line%%=*}
  value=$(printf '%s' "${line#*=}" | trim)
  [[ -z $value ]] && continue
  if is_in "$key" "${SECRET_KEYS[@]}"; then
    name=$(printf '%s' "$key" | tr 'A-Z_' 'a-z-')
    printf '%s' "$value" | put_secret "$name" --data-file=-
    secrets+=("$key=$name:latest")
  elif ! is_in "$key" "${SKIP_KEYS[@]}"; then
    printf '%s: "%s"\n' "$key" "$value" >>"$tmp_env"
  fi
done < <(grep -E '^[A-Z_]+=' "$ENV_FILE")

if [[ -f secrets/private.key ]]; then
  put_secret vonage-private-key --data-file=secrets/private.key
  secrets+=("/secrets/vonage/private.key=vonage-private-key:latest")
  echo 'VONAGE_PRIVATE_KEY_PATH: "/secrets/vonage/private.key"' >>"$tmp_env"
fi

# State is in memory, so exactly one always-on instance (no cold start, WebSockets stay up).
if grep -qE '^USE_FIXTURES=(false|0)' "$ENV_FILE"; then
  [[ -f data/arbio/data/_meta.json ]] || { echo "real mode needs the data pack: make fetch-data" >&2; exit 1; }
  rm -rf "$pack_dir" && cp -R data/arbio/data "$pack_dir"
  echo 'DATA_DIR: "/app/datapack"' >>"$tmp_env"
fi

gcloud run deploy "$SERVICE" --source api --project "$PROJECT" --region "$REGION" \
  --port 8000 --allow-unauthenticated --min-instances 1 --max-instances 1 \
  --timeout 3600 --memory 1Gi --no-cpu-throttling \
  --env-vars-file "$tmp_env" --set-secrets "$(IFS=,; echo "${secrets[*]}")" --quiet
