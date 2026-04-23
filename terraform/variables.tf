variable "project_id" {
  type        = string
  description = "GCP project ID"
}

variable "region" {
  type        = string
  default     = "europe-west1"
  description = "GCP region for Cloud Run and BigQuery"
}

variable "service_name" {
  type        = string
  default     = "nutrition-bot"
  description = "Cloud Run service name (also used as image name)"
}

variable "image_tag" {
  type        = string
  default     = "latest"
  description = "Docker image tag to deploy — bump this to force a new revision"
}

variable "telegram_bot_token" {
  type      = string
  sensitive = true
}

variable "openai_api_key" {
  type      = string
  sensitive = true
}

variable "webhook_secret" {
  type      = string
  sensitive = true
  description = "Random hex string used as the webhook URL path segment"
}

variable "bq_dataset" {
  type    = string
  default = "nutrition"
}

variable "daily_calorie_target" {
  type    = number
  default = 2000
}
