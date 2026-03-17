variable "primary_region" {
  description = "AWS region for the primary deployment"
  type        = string
  default     = "us-east-1"
}

variable "secondary_region" {
  description = "AWS region for the secondary (DR / EU) deployment"
  type        = string
  default     = "eu-west-1"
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

variable "domain_name" {
  description = "Root domain name for the platform (e.g. deepgenomeresearch.com)"
  type        = string
}

# ── VPC / Networking ─────────────────────────────────────────────────

variable "primary_vpc_id" {
  description = "VPC ID in the primary region"
  type        = string
}

variable "secondary_vpc_id" {
  description = "VPC ID in the secondary region"
  type        = string
}

variable "primary_subnet_ids" {
  description = "Subnet IDs in the primary region for general workloads"
  type        = list(string)
}

variable "secondary_subnet_ids" {
  description = "Subnet IDs in the secondary region for general workloads"
  type        = list(string)
}

# ── Database ─────────────────────────────────────────────────────────

variable "primary_db_subnet_group_name" {
  description = "DB subnet group name in the primary region"
  type        = string
}

variable "secondary_db_subnet_group_name" {
  description = "DB subnet group name in the secondary region"
  type        = string
}

variable "primary_db_security_group_id" {
  description = "Security group ID for the Aurora cluster in the primary region"
  type        = string
}

variable "secondary_db_security_group_id" {
  description = "Security group ID for the Aurora cluster in the secondary region"
  type        = string
}

variable "primary_db_instance_count" {
  description = "Number of Aurora Serverless v2 instances in the primary cluster"
  type        = number
  default     = 2
}

variable "secondary_db_instance_count" {
  description = "Number of Aurora Serverless v2 read-replica instances in the secondary cluster"
  type        = number
  default     = 1
}

# ── Redis ────────────────────────────────────────────────────────────

variable "primary_redis_subnet_ids" {
  description = "Subnet IDs for the ElastiCache cluster in the primary region"
  type        = list(string)
}

variable "secondary_redis_subnet_ids" {
  description = "Subnet IDs for the ElastiCache cluster in the secondary region"
  type        = list(string)
}

variable "primary_redis_security_group_id" {
  description = "Security group ID for Redis in the primary region"
  type        = string
}

variable "secondary_redis_security_group_id" {
  description = "Security group ID for Redis in the secondary region"
  type        = string
}

variable "redis_node_type" {
  description = "ElastiCache node type for the Redis clusters"
  type        = string
  default     = "cache.r7g.large"
}
