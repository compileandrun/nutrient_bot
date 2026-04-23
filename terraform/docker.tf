# Equivalent of deploy.sh steps 1–2: docker build + push.
#
# Terraform isn't designed for building images — this null_resource bridges
# that gap using local-exec. In a real CI/CD pipeline (Cloud Build, GitHub
# Actions) you'd do this step there and just pass the image tag as a variable.
#
# The trigger hash means Terraform only rebuilds when a .py file or the
# Dockerfile actually changes, not on every `terraform apply`.
resource "null_resource" "docker_build_push" {
  triggers = {
    py_sources  = sha256(join("", [for f in fileset("${path.module}/..", "*.py") : filesha256("${path.module}/../${f}")]))
    dockerfile  = filesha256("${path.module}/../Dockerfile")
    image_tag   = var.image_tag
  }

  provisioner "local-exec" {
    command = <<-EOT
      gcloud auth configure-docker --quiet
      docker build -t ${local.image} ${path.module}/..
      docker push ${local.image}
    EOT
  }
}
