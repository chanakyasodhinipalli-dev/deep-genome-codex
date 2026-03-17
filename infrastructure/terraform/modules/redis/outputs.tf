output "primary_endpoint" {
  description = "Redis primary endpoint address"
  value       = "${aws_elasticache_replication_group.main.primary_endpoint_address}:6379"
}

output "primary_endpoint_address" {
  description = "Redis primary endpoint hostname"
  value       = aws_elasticache_replication_group.main.primary_endpoint_address
}

output "port" {
  description = "Redis port"
  value       = 6379
}

output "secret_arn" {
  description = "ARN of the Secrets Manager secret containing Redis auth token"
  value       = aws_secretsmanager_secret.redis_auth.arn
}

output "security_group_id" {
  description = "Security group ID for the Redis cluster"
  value       = aws_security_group.redis.id
}
