variable "product_id" {
  description = "AWS Marketplace product ID for the Deep Genome Research SaaS listing"
  type        = string
}

variable "region" {
  description = "AWS region for the Marketplace integration resources"
  type        = string
  default     = "us-east-1"
}

variable "environment" {
  description = "Deployment environment (dev, staging, production)"
  type        = string
  default     = "production"

  validation {
    condition     = contains(["dev", "staging", "production"], var.environment)
    error_message = "Environment must be dev, staging, or production."
  }
}

variable "notification_email" {
  description = "Email address for marketplace subscription event notifications. Leave empty to skip email subscription."
  type        = string
  default     = ""
}
