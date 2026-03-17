output "global_db_endpoint" {
  description = "Aurora Global Database writer endpoint (primary region)"
  value       = aws_rds_cluster.primary.endpoint
}

output "global_db_reader_endpoint" {
  description = "Aurora Global Database reader endpoint (primary region)"
  value       = aws_rds_cluster.primary.reader_endpoint
}

output "primary_endpoint" {
  description = "Primary region Aurora cluster endpoint"
  value       = aws_rds_cluster.primary.endpoint
}

output "secondary_endpoint" {
  description = "Secondary region Aurora cluster reader endpoint"
  value       = aws_rds_cluster.secondary.reader_endpoint
}

output "cdn_distribution_id" {
  description = "CloudFront distribution ID for the global CDN"
  value       = aws_cloudfront_distribution.global_cdn.id
}

output "cdn_domain_name" {
  description = "CloudFront distribution domain name"
  value       = aws_cloudfront_distribution.global_cdn.domain_name
}

output "primary_redis_endpoint" {
  description = "Primary region Redis primary endpoint"
  value       = aws_elasticache_replication_group.primary_redis.primary_endpoint_address
}

output "secondary_redis_endpoint" {
  description = "Secondary region Redis endpoint"
  value       = aws_elasticache_replication_group.secondary_redis.primary_endpoint_address
}

output "global_sessions_table_name" {
  description = "DynamoDB global sessions table name"
  value       = aws_dynamodb_table.global_sessions.name
}

output "global_config_table_name" {
  description = "DynamoDB global config table name"
  value       = aws_dynamodb_table.global_config.name
}

output "route53_zone_id" {
  description = "Route53 hosted zone ID"
  value       = aws_route53_zone.primary.zone_id
}

output "primary_s3_bucket" {
  description = "Primary region S3 data bucket name"
  value       = aws_s3_bucket.primary_data.id
}

output "secondary_s3_bucket" {
  description = "Secondary region S3 data bucket name"
  value       = aws_s3_bucket.secondary_data.id
}

output "primary_certificate_arn" {
  description = "ACM certificate ARN in the primary region"
  value       = aws_acm_certificate.primary.arn
}

output "secondary_certificate_arn" {
  description = "ACM certificate ARN in the secondary region"
  value       = aws_acm_certificate.secondary.arn
}
