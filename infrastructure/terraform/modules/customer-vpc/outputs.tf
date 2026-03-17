output "vpc_id" {
  description = "ID of the VPC"
  value       = aws_vpc.main.id
}

output "vpc_cidr" {
  description = "CIDR block of the VPC"
  value       = aws_vpc.main.cidr_block
}

output "public_subnet_ids" {
  description = "IDs of public subnets"
  value       = aws_subnet.public[*].id
}

output "private_subnet_ids" {
  description = "IDs of private subnets"
  value       = aws_subnet.private[*].id
}

output "eks_cluster_name" {
  description = "Name of the EKS cluster"
  value       = aws_eks_cluster.main.name
}

output "eks_cluster_endpoint" {
  description = "Endpoint URL for the EKS cluster API server"
  value       = aws_eks_cluster.main.endpoint
}

output "eks_cluster_certificate_authority" {
  description = "Base64 encoded certificate data for the EKS cluster"
  value       = aws_eks_cluster.main.certificate_authority[0].data
  sensitive   = true
}

output "eks_cluster_security_group_id" {
  description = "Security group ID of the EKS cluster"
  value       = aws_security_group.eks_cluster.id
}

output "eks_node_security_group_id" {
  description = "Security group ID of the EKS worker nodes"
  value       = aws_security_group.eks_nodes.id
}

output "database_endpoint" {
  description = "Endpoint of the RDS PostgreSQL instance"
  value       = aws_db_instance.main.endpoint
}

output "database_url" {
  description = "Full PostgreSQL connection URL"
  value       = "postgresql+asyncpg://deepgenome:${random_password.rds.result}@${aws_db_instance.main.endpoint}/deepgenome?sslmode=require"
  sensitive   = true
}

output "database_password" {
  description = "Password for the RDS PostgreSQL instance"
  value       = random_password.rds.result
  sensitive   = true
}

output "redis_endpoint" {
  description = "Primary endpoint of the ElastiCache Redis cluster"
  value       = aws_elasticache_replication_group.main.primary_endpoint_address
}

output "redis_auth_token" {
  description = "Auth token for Redis cluster"
  value       = random_password.redis.result
  sensitive   = true
}

output "redis_url" {
  description = "Full Redis connection URL"
  value       = "rediss://:${random_password.redis.result}@${aws_elasticache_replication_group.main.primary_endpoint_address}:6379/0"
  sensitive   = true
}

output "s3_bucket_datasets" {
  description = "Name of the datasets S3 bucket"
  value       = aws_s3_bucket.datasets.id
}

output "s3_bucket_reports" {
  description = "Name of the reports S3 bucket"
  value       = aws_s3_bucket.reports.id
}

output "s3_bucket_models" {
  description = "Name of the models S3 bucket"
  value       = aws_s3_bucket.models.id
}

output "s3_bucket_hipaa_audit" {
  description = "Name of the HIPAA audit log S3 bucket"
  value       = aws_s3_bucket.hipaa_audit.id
}

output "kms_key_arn" {
  description = "ARN of the KMS key used for encryption"
  value       = aws_kms_key.main.arn
}

output "kms_key_id" {
  description = "ID of the KMS key used for encryption"
  value       = aws_kms_key.main.key_id
}

output "eks_node_role_arn" {
  description = "ARN of the IAM role for EKS nodes"
  value       = aws_iam_role.eks_node_group.arn
}

output "eks_cluster_role_arn" {
  description = "ARN of the IAM role for EKS cluster"
  value       = aws_iam_role.eks_cluster.arn
}
