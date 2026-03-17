variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment"
  type        = string
}

variable "namespace" {
  description = "Kubernetes namespace for Qdrant deployment"
  type        = string
  default     = "deep-genome"
}

variable "replica_count" {
  description = "Number of Qdrant replicas"
  type        = number
  default     = 1
}

variable "storage_size" {
  description = "Persistent volume size for Qdrant data"
  type        = string
  default     = "50Gi"
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
