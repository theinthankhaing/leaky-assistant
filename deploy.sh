#!/usr/bin/env bash
# Deploy Leaky Assistant to Cloud Run with its own least-privilege service account.
# Run from Cloud Shell (or any terminal with gcloud), inside the leaky-assistant folder:
#   bash deploy.sh
set -euo pipefail

PROJECT=your-project-id
REGION=asia-southeast1            # Singapore
SERVICE=leaky-assistant
SA_NAME=leaky-assistant-sa
SA="$SA_NAME@$PROJECT.iam.gserviceaccount.com"
MODEL="${LEAKY_MODEL:-gemini-3.8-flash}"

gcloud config set project "$PROJECT"

echo "==> Enabling APIs"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  aiplatform.googleapis.com dlp.googleapis.com

echo "==> Creating a dedicated service account (only if missing)"
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SA_NAME" --display-name="Leaky Assistant (least privilege)"

echo "==> Granting ONLY what the app needs: call Gemini and call SDP"
for ROLE in roles/aiplatform.user roles/dlp.user; do
  gcloud projects add-iam-policy-binding "$PROJECT" \
    --member="serviceAccount:$SA" --role="$ROLE" --condition=None --quiet >/dev/null
done

echo "==> Deploying (private: no public access)"
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --service-account "$SA" \
  --no-allow-unauthenticated \
  --session-affinity \
  --max-instances 1 \
  --memory 1Gi \
  --set-env-vars "GOOGLE_CLOUD_PROJECT=$PROJECT,LEAKY_MODEL=$MODEL" \
  --quiet

echo
echo "Done. To open the app, run:"
echo "  gcloud run services proxy $SERVICE --region $REGION --port 8080"
echo "then open http://localhost:8080 (in Cloud Shell: Web Preview > Preview on port 8080)."
