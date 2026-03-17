variable "project_name" {
  description = "Project name for resource naming"
  type        = string
}

variable "environment" {
  description = "Deployment environment"
  type        = string
}

variable "vpc_id" {
  description = "VPC ID where OpenSearch will be deployed"
  type        = string
}

variable "subnet_ids" {
  description = "Subnet IDs for the OpenSearch domain"
  type        = list(string)
}

variable "eks_security_group_id" {
  description = "Security group ID of EKS cluster for ingress rules"
  type        = string
}

variable "instance_type" {
  description = "OpenSearch instance type"
  type        = string
  default     = "t3.medium.search"
}

variable "instance_count" {
  description = "Number of OpenSearch instances"
  type        = number
  default     = 1
}

variable "ebs_volume_size" {
  description = "EBS volume size in GB for each OpenSearch node"
  type        = number
  default     = 100
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default     = {}
}
