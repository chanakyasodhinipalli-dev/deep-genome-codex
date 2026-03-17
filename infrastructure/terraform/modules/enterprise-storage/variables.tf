variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment (dev, staging, production)"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID for security groups and networking"
  type        = string
}

variable "subnet_ids" {
  description = "Subnet IDs for EFS mount targets and FSx Lustre"
  type        = list(string)
}

variable "kms_key_arn" {
  description = "Optional external KMS key ARN (if not provided, a new CMK is created)"
  type        = string
  default     = ""
}

variable "lustre_capacity_gb" {
  description = "Storage capacity for FSx Lustre file system in GB (minimum 1200, increments of 2400)"
  type        = number
  default     = 4800

  validation {
    condition     = var.lustre_capacity_gb >= 1200 && var.lustre_capacity_gb % 2400 == 0 || var.lustre_capacity_gb == 1200
    error_message = "FSx Lustre capacity must be 1200 GB or a multiple of 2400 GB."
  }
}

variable "efs_provisioned_throughput_mibps" {
  description = "Provisioned throughput for EFS in MiB/s (1-3414)"
  type        = number
  default     = 256

  validation {
    condition     = var.efs_provisioned_throughput_mibps >= 1 && var.efs_provisioned_throughput_mibps <= 3414
    error_message = "EFS provisioned throughput must be between 1 and 3414 MiB/s."
  }
}

variable "enable_cross_region_replication" {
  description = "Enable S3 cross-region replication to DR region"
  type        = bool
  default     = false
}

variable "dr_region" {
  description = "Disaster recovery region for cross-region replication"
  type        = string
  default     = "us-west-2"
}

variable "data_retention_days" {
  description = "Number of days to retain data before expiration of noncurrent versions"
  type        = number
  default     = 2555

  validation {
    condition     = var.data_retention_days >= 365
    error_message = "Data retention must be at least 365 days for compliance."
  }
}

variable "archive_transition_days" {
  description = "Number of days before transitioning to Glacier/Archive Access tier"
  type        = number
  default     = 90
}

variable "deep_archive_transition_days" {
  description = "Number of days before transitioning to Deep Archive tier"
  type        = number
  default     = 365
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
