resource "google_cloud_run_v2_service" "bot" {
  name     = var.service_name
  location = var.region

  template {
    service_account = google_service_account.cloud_run.email
    timeout         = "120s"

    containers {
      image = local.image

      resources {
        limits = {
          memory = "512Mi"
          cpu    = "1000m"
        }
      }

      env { name = "TELEGRAM_BOT_TOKEN";    value = var.telegram_bot_token }
      env { name = "OPENAI_API_KEY";        value = var.openai_api_key }
      env { name = "WEBHOOK_SECRET";        value = var.webhook_secret }
      env { name = "GCP_PROJECT_ID";        value = var.project_id }
      env { name = "BQ_DATASET";            value = var.bq_dataset }
      env { name = "DAILY_CALORIE_TARGET";  value = tostring(var.daily_calorie_target) }
    }
  }

  depends_on = [
    null_resource.docker_build_push,
    google_bigquery_dataset.nutrition,
  ]
}

# Allow Telegram (unauthenticated) to POST to the webhook endpoint.
resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  name     = google_cloud_run_v2_service.bot.name
  location = var.region
  role     = "roles/run.invoker"
  member   = "allUsers"
}
