output "enterprise_data_bucket" {
  description = "Name of the enterprise data S3 bucket"
  value       = aws_s3_bucket.enterprise_data.id
}

output "enterprise_data_bucket_arn" {
  description = "ARN of the enterprise data S3 bucket"
  value       = aws_s3_bucket.enterprise_data.arn
}

output "genomic_data_lake_bucket" {
  description = "Name of the genomic data lake S3 bucket"
  value       = aws_s3_bucket.genomic_data_lake.id
}

output "genomic_data_lake_bucket_arn" {
  description = "ARN of the genomic data lake S3 bucket"
  value       = aws_s3_bucket.genomic_data_lake.arn
}

output "lustre_filesystem_id" {
  description = "ID of the FSx Lustre high-performance file system"
  value       = aws_fsx_lustre_file_system.high_performance.id
}

output "lustre_filesystem_dns_name" {
  description = "DNS name of the FSx Lustre file system"
  value       = aws_fsx_lustre_file_system.high_performance.dns_name
}

output "lustre_filesystem_mount_name" {
  description = "Mount name of the FSx Lustre file system"
  value       = aws_fsx_lustre_file_system.high_performance.mount_name
}

output "efs_filesystem_id" {
  description = "ID of the EFS shared models file system"
  value       = aws_efs_file_system.shared_models.id
}

output "efs_filesystem_dns_name" {
  description = "DNS name of the EFS shared models file system"
  value       = aws_efs_file_system.shared_models.dns_name
}

output "storage_kms_key_arn" {
  description = "ARN of the KMS CMK used for storage encryption"
  value       = aws_kms_key.storage_cmk.arn
}

output "storage_kms_key_id" {
  description = "ID of the KMS CMK used for storage encryption"
  value       = aws_kms_key.storage_cmk.key_id
}

output "lustre_security_group_id" {
  description = "ID of the security group for FSx Lustre"
  value       = aws_security_group.lustre.id
}

output "efs_security_group_id" {
  description = "ID of the security group for EFS"
  value       = aws_security_group.efs.id
}
