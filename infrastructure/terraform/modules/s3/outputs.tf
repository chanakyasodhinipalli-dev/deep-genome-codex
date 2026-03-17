output "bucket_names" {
  description = "Map of bucket purpose to bucket name"
  value = {
    for key, bucket in aws_s3_bucket.buckets : key => bucket.id
  }
}

output "bucket_arns" {
  description = "Map of bucket purpose to bucket ARN"
  value = {
    for key, bucket in aws_s3_bucket.buckets : key => bucket.arn
  }
}

output "datasets_bucket_name" {
  description = "Name of the datasets bucket"
  value       = aws_s3_bucket.buckets["datasets"].id
}

output "reports_bucket_name" {
  description = "Name of the reports bucket"
  value       = aws_s3_bucket.buckets["reports"].id
}

output "models_bucket_name" {
  description = "Name of the models bucket"
  value       = aws_s3_bucket.buckets["models"].id
}
