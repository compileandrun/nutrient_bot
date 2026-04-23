# Equivalent of deploy.sh step 4: register the webhook URL with Telegram.
# Re-runs whenever the service URL or webhook secret changes.
resource "null_resource" "register_webhook" {
  triggers = {
    service_url    = google_cloud_run_v2_service.bot.uri
    webhook_secret = var.webhook_secret
  }

  provisioner "local-exec" {
    command = <<-EOT
      curl -s -X POST \
        "https://api.telegram.org/bot${var.telegram_bot_token}/setWebhook" \
        -H "Content-Type: application/json" \
        -d '{"url": "${google_cloud_run_v2_service.bot.uri}/webhook/${var.webhook_secret}", "drop_pending_updates": true}'
    EOT
  }

  depends_on = [google_cloud_run_v2_service.bot]
}
