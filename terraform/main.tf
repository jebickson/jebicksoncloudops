provider "aws" {
  region = var.region
  default_tags {
    tags = {
      Project   = "JebiCloudOps"
      ManagedBy = "Terraform"
    }
  }
}

variable "region" {
  type    = string
  default = "us-east-1"
}

variable "create_registry" {
  type        = bool
  default     = false
  description = "Explicitly opt in to creating an AWS ECR repository."
}

resource "aws_ecr_repository" "api" {
  count                = var.create_registry ? 1 : 0
  name                 = "jebicloudops-api"
  image_tag_mutability = "IMMUTABLE"
  force_delete         = false

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }
}

resource "aws_ecr_lifecycle_policy" "api" {
  count      = var.create_registry ? 1 : 0
  repository = aws_ecr_repository.api[0].name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Expire untagged images after 14 days"
      selection = {
        tagStatus   = "untagged"
        countType   = "sinceImagePushed"
        countUnit   = "days"
        countNumber = 14
      }
      action = { type = "expire" }
    }]
  })
}

output "registry_url" {
  value = try(aws_ecr_repository.api[0].repository_url, null)
}
