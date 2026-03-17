variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment"
  type        = string
}

variable "cors_allowed_origins" {
  description = "Allowed origins for CORS on S3 buckets"
  type        = list(string)
  default     = ["https://*.deepgenomeresearch.com"]
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
