output "service_url" {
  value       = google_cloud_run_v2_service.bot.uri
  description = "Cloud Run service URL"
}

output "webhook_url" {
  value       = "${google_cloud_run_v2_service.bot.uri}/webhook/${var.webhook_secret}"
  sensitive   = true
  description = "Full Telegram webhook URL — run: terraform output webhook_url"
}
