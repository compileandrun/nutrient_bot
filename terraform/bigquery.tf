resource "google_bigquery_dataset" "nutrition" {
  dataset_id = var.bq_dataset
  location   = var.region
  description = "Nutrition Bot meal logs and daily limits"
}
