variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, staging, production)"
  type        = string
}

variable "cluster_name" {
  description = "EKS cluster name"
  type        = string
}

variable "cluster_version" {
  description = "EKS cluster Kubernetes version"
  type        = string
}

variable "node_role_arn" {
  description = "ARN of the IAM role for EKS nodes"
  type        = string
}

variable "subnet_ids" {
  description = "Subnet IDs for the GPU enterprise node groups"
  type        = list(string)
}

variable "security_group_ids" {
  description = "Security group IDs for GPU enterprise instances (must allow EFA traffic)"
  type        = list(string)
  default     = []
}

variable "reserved_gpu_count" {
  description = "Number of H100 GPUs to reserve (each p5.48xlarge has 8 H100s)"
  type        = number
  default     = 16

  validation {
    condition     = var.reserved_gpu_count >= 8 && var.reserved_gpu_count % 8 == 0
    error_message = "reserved_gpu_count must be a multiple of 8 (each p5.48xlarge has 8 H100 GPUs)."
  }
}

variable "min_gpu_nodes" {
  description = "Minimum number of reserved GPU nodes in the node group"
  type        = number
  default     = 2
}

variable "max_gpu_nodes" {
  description = "Maximum number of reserved GPU nodes in the node group"
  type        = number
  default     = 4
}

variable "burst_max_nodes" {
  description = "Maximum number of spot burst GPU nodes for overflow capacity"
  type        = number
  default     = 4
}

variable "gpu_instance_types" {
  description = "EC2 instance types for enterprise GPU reserved nodes"
  type        = list(string)
  default     = ["p5.48xlarge"]
}

variable "reservation_duration_days" {
  description = "Duration of the EC2 capacity reservation in days"
  type        = number
  default     = 365

  validation {
    condition     = var.reservation_duration_days >= 30
    error_message = "Reservation duration must be at least 30 days."
  }
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
