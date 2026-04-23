#!/bin/bash
# ============================================================
# deploy.sh — Build, deploy to Cloud Run, register webhook
# Run this once to deploy; re-run after any code changes.
# ============================================================
set -e  # exit on any error

# ── CONFIG — edit these three lines ────────────────────────
PROJECT_ID="manifest-surfer-352407"
REGION="europe-west1"          # change to your preferred region
SERVICE_NAME="nutrition-bot"
# ───────────────────────────────────────────────────────────

IMAGE="gcr.io/$PROJECT_ID/$SERVICE_NAME"

echo "▶ Step 1/4 — Authenticating with GCP..."
#gcloud auth configure-docker --quiet

echo "▶ Step 2/4 — Building and pushing Docker image..."
#docker build -t "$IMAGE" .
#docker push "$IMAGE"

echo "▶ Step 3/4 — Deploying to Cloud Run..."
gcloud run deploy "$SERVICE_NAME" \
  --image "$IMAGE" \
  --platform managed \
  --region "$REGION" \
  --project "$PROJECT_ID" \
  --allow-unauthenticated \
  --timeout 120 \
  --memory 512Mi \
  --set-env-vars "TELEGRAM_BOT_TOKEN=$TELEGRAM_BOT_TOKEN" \
  --set-env-vars "OPENAI_API_KEY=$OPENAI_API_KEY" \
  --set-env-vars "GCP_PROJECT_ID=$PROJECT_ID" \
  --set-env-vars "BQ_DATASET=$BQ_DATASET" \
  --set-env-vars "WEBHOOK_SECRET=$WEBHOOK_SECRET" \
  --set-env-vars "DAILY_CALORIE_TARGET=${DAILY_CALORIE_TARGET:-2000}"

# Get the Cloud Run URL that was just assigned
SERVICE_URL=$(gcloud run services describe "$SERVICE_NAME" \
  --platform managed \
  --region "$REGION" \
  --project "$PROJECT_ID" \
  --format "value(status.url)")

echo ""
echo "✅ Deployed to: $SERVICE_URL"

echo ""
echo "▶ Step 4/4 — Registering webhook with Telegram..."
WEBHOOK_URL="$SERVICE_URL/webhook/$WEBHOOK_SECRET"

curl -s -X POST "https://api.telegram.org/bot$TELEGRAM_BOT_TOKEN/setWebhook" \
  -H "Content-Type: application/json" \
  -d "{\"url\": \"$WEBHOOK_URL\", \"drop_pending_updates\": true}" \
  | python3 -m json.tool

echo ""
echo "🎉 Done! Your bot is live."
echo "   Webhook URL: $WEBHOOK_URL"
echo ""
echo "To verify the webhook is set correctly, run:"
echo "  curl https://api.telegram.org/bot\$TELEGRAM_BOT_TOKEN/getWebhookInfo"
