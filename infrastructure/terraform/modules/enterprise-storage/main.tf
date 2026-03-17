# ──────────────────────────────────────────────────────────────────────
# Enterprise Storage Module (Multi-PB)
# Provisions S3 buckets with Intelligent-Tiering, FSx Lustre for
# high-performance GPU training data, EFS for shared model artifacts,
# and cross-region replication for disaster recovery.
# ──────────────────────────────────────────────────────────────────────

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
  }
}

data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

locals {
  name_prefix = "${var.project_name}-${var.environment}"
  account_id  = data.aws_caller_identity.current.account_id

  common_tags = {
    Project     = "deep-genome-codex"
    Environment = var.environment
    Component   = "enterprise-storage"
    ManagedBy   = "terraform"
  }
}

# ── KMS Customer Managed Key for Storage Encryption ──────────────────

resource "aws_kms_key" "storage_cmk" {
  description             = "CMK for Deep Genome enterprise storage encryption"
  deletion_window_in_days = 30
  enable_key_rotation     = true
  multi_region            = var.enable_cross_region_replication

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "EnableRootAccountAccess"
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${local.account_id}:root"
        }
        Action   = "kms:*"
        Resource = "*"
      },
      {
        Sid    = "AllowS3ServiceAccess"
        Effect = "Allow"
        Principal = {
          Service = "s3.amazonaws.com"
        }
        Action = [
          "kms:Decrypt",
          "kms:GenerateDataKey",
        ]
        Resource = "*"
      },
      {
        Sid    = "AllowFSxServiceAccess"
        Effect = "Allow"
        Principal = {
          Service = "fsx.amazonaws.com"
        }
        Action = [
          "kms:Decrypt",
          "kms:GenerateDataKey",
          "kms:CreateGrant",
          "kms:DescribeKey",
        ]
        Resource = "*"
      },
      {
        Sid    = "AllowEFSServiceAccess"
        Effect = "Allow"
        Principal = {
          Service = "elasticfilesystem.amazonaws.com"
        }
        Action = [
          "kms:Decrypt",
          "kms:GenerateDataKey",
          "kms:CreateGrant",
          "kms:DescribeKey",
        ]
        Resource = "*"
      },
    ]
  })

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-storage-cmk"
  })
}

resource "aws_kms_alias" "storage_cmk" {
  name          = "alias/${local.name_prefix}-storage"
  target_key_id = aws_kms_key.storage_cmk.key_id
}

# ── Enterprise Data Bucket ───────────────────────────────────────────

resource "aws_s3_bucket" "enterprise_data" {
  bucket = "${local.name_prefix}-enterprise-data"

  object_lock_enabled = true

  tags = merge(local.common_tags, {
    Name    = "${local.name_prefix}-enterprise-data"
    Purpose = "enterprise-data"
    Tier    = "compliance"
  })
}

resource "aws_s3_bucket_versioning" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.storage_cmk.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_object_lock_configuration" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id

  rule {
    default_retention {
      mode = "COMPLIANCE"
      days = var.data_retention_days
    }
  }
}

resource "aws_s3_bucket_intelligent_tiering_configuration" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id
  name   = "enterprise-data-tiering"

  tiering {
    access_tier = "ARCHIVE_ACCESS"
    days        = var.archive_transition_days
  }

  tiering {
    access_tier = "DEEP_ARCHIVE_ACCESS"
    days        = var.deep_archive_transition_days
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id

  rule {
    id     = "intelligent-tiering"
    status = "Enabled"

    transition {
      days          = 0
      storage_class = "INTELLIGENT_TIERING"
    }

    noncurrent_version_transition {
      noncurrent_days = 30
      storage_class   = "STANDARD_IA"
    }

    noncurrent_version_transition {
      noncurrent_days = var.archive_transition_days
      storage_class   = "GLACIER"
    }

    noncurrent_version_transition {
      noncurrent_days = var.deep_archive_transition_days
      storage_class   = "DEEP_ARCHIVE"
    }

    noncurrent_version_expiration {
      noncurrent_days = var.data_retention_days
    }
  }
}

resource "aws_s3_bucket_inventory" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id
  name   = "enterprise-data-inventory"

  included_object_versions = "All"

  schedule {
    frequency = "Weekly"
  }

  destination {
    bucket {
      format     = "Parquet"
      bucket_arn = aws_s3_bucket.enterprise_data.arn
      prefix     = "_inventory"
      encryption {
        sse_kms {
          key_id = aws_kms_key.storage_cmk.arn
        }
      }
    }
  }

  optional_fields = [
    "Size",
    "LastModifiedDate",
    "StorageClass",
    "ETag",
    "IntelligentTieringAccessTier",
    "EncryptionStatus",
    "ObjectLockRetainUntilDate",
    "ObjectLockMode",
  ]
}

resource "aws_s3_bucket_policy" "enterprise_data" {
  bucket = aws_s3_bucket.enterprise_data.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "EnforceTLSOnly"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource = [
          aws_s3_bucket.enterprise_data.arn,
          "${aws_s3_bucket.enterprise_data.arn}/*",
        ]
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      },
      {
        Sid       = "EnforceKMSEncryption"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${aws_s3_bucket.enterprise_data.arn}/*"
        Condition = {
          StringNotEquals = {
            "s3:x-amz-server-side-encryption" = "aws:kms"
          }
        }
      },
    ]
  })
}

# ── Genomic Data Lake Bucket (Petabyte-Scale) ────────────────────────

resource "aws_s3_bucket" "genomic_data_lake" {
  bucket = "${local.name_prefix}-genomic-data-lake"

  tags = merge(local.common_tags, {
    Name    = "${local.name_prefix}-genomic-data-lake"
    Purpose = "genomic-data-lake"
    Tier    = "analytics"
  })
}

resource "aws_s3_bucket_versioning" "genomic_data_lake" {
  bucket = aws_s3_bucket.genomic_data_lake.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "genomic_data_lake" {
  bucket = aws_s3_bucket.genomic_data_lake.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.storage_cmk.arn
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "genomic_data_lake" {
  bucket = aws_s3_bucket.genomic_data_lake.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_intelligent_tiering_configuration" "genomic_data_lake" {
  bucket = aws_s3_bucket.genomic_data_lake.id
  name   = "genomic-data-lake-tiering"

  tiering {
    access_tier = "ARCHIVE_ACCESS"
    days        = var.archive_transition_days
  }

  tiering {
    access_tier = "DEEP_ARCHIVE_ACCESS"
    days        = var.deep_archive_transition_days
  }
}

resource "aws_s3_bucket_analytics_configuration" "genomic_data_lake" {
  bucket = aws_s3_bucket.genomic_data_lake.id
  name   = "genomic-data-lake-analytics"

  storage_class_analysis {
    data_export {
      destination {
        s3_bucket_destination {
          bucket_arn = aws_s3_bucket.genomic_data_lake.arn
          prefix     = "_analytics"
          format     = "CSV"
        }
      }
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "genomic_data_lake" {
  bucket = aws_s3_bucket.genomic_data_lake.id

  # Raw genomic data: aggressive tiering
  rule {
    id     = "raw-data-lifecycle"
    status = "Enabled"

    filter {
      prefix = "raw/"
    }

    transition {
      days          = 30
      storage_class = "INTELLIGENT_TIERING"
    }

    noncurrent_version_transition {
      noncurrent_days = 30
      storage_class   = "GLACIER"
    }

    noncurrent_version_expiration {
      noncurrent_days = var.data_retention_days
    }
  }

  # Processed data: moderate tiering
  rule {
    id     = "processed-data-lifecycle"
    status = "Enabled"

    filter {
      prefix = "processed/"
    }

    transition {
      days          = 60
      storage_class = "INTELLIGENT_TIERING"
    }

    noncurrent_version_transition {
      noncurrent_days = 60
      storage_class   = "STANDARD_IA"
    }

    noncurrent_version_transition {
      noncurrent_days = 180
      storage_class   = "GLACIER"
    }

    noncurrent_version_expiration {
      noncurrent_days = var.data_retention_days
    }
  }

  # Results: keep warm longer
  rule {
    id     = "results-data-lifecycle"
    status = "Enabled"

    filter {
      prefix = "results/"
    }

    transition {
      days          = var.archive_transition_days
      storage_class = "INTELLIGENT_TIERING"
    }

    noncurrent_version_transition {
      noncurrent_days = var.archive_transition_days
      storage_class   = "STANDARD_IA"
    }

    noncurrent_version_expiration {
      noncurrent_days = var.data_retention_days
    }
  }

  # Multipart upload cleanup
  rule {
    id     = "abort-incomplete-multipart"
    status = "Enabled"

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }
}

resource "aws_s3_bucket_policy" "genomic_data_lake" {
  bucket = aws_s3_bucket.genomic_data_lake.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "EnforceTLSOnly"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource = [
          aws_s3_bucket.genomic_data_lake.arn,
          "${aws_s3_bucket.genomic_data_lake.arn}/*",
        ]
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      },
      {
        Sid       = "EnforceKMSEncryption"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:PutObject"
        Resource  = "${aws_s3_bucket.genomic_data_lake.arn}/*"
        Condition = {
          StringNotEquals = {
            "s3:x-amz-server-side-encryption" = "aws:kms"
          }
        }
      },
    ]
  })
}

# ── Cross-Region Replication (Enterprise Data to DR Region) ──────────

resource "aws_iam_role" "replication" {
  count = var.enable_cross_region_replication ? 1 : 0

  name = "${local.name_prefix}-enterprise-storage-replication"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "s3.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })

  tags = local.common_tags
}

resource "aws_iam_role_policy" "replication" {
  count = var.enable_cross_region_replication ? 1 : 0

  name = "${local.name_prefix}-enterprise-storage-replication"
  role = aws_iam_role.replication[0].id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetReplicationConfiguration",
          "s3:ListBucket",
        ]
        Resource = [
          aws_s3_bucket.enterprise_data.arn,
          aws_s3_bucket.genomic_data_lake.arn,
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObjectVersionForReplication",
          "s3:GetObjectVersionAcl",
          "s3:GetObjectVersionTagging",
        ]
        Resource = [
          "${aws_s3_bucket.enterprise_data.arn}/*",
          "${aws_s3_bucket.genomic_data_lake.arn}/*",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ReplicateObject",
          "s3:ReplicateDelete",
          "s3:ReplicateTags",
          "s3:ObjectOwnerOverrideToBucketOwner",
        ]
        Resource = [
          "arn:aws:s3:::${local.name_prefix}-enterprise-data-dr/*",
          "arn:aws:s3:::${local.name_prefix}-genomic-data-lake-dr/*",
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "kms:Decrypt",
          "kms:GenerateDataKey",
        ]
        Resource = [aws_kms_key.storage_cmk.arn]
      },
    ]
  })
}

resource "aws_s3_bucket_replication_configuration" "enterprise_data" {
  count = var.enable_cross_region_replication ? 1 : 0

  depends_on = [aws_s3_bucket_versioning.enterprise_data]

  role   = aws_iam_role.replication[0].arn
  bucket = aws_s3_bucket.enterprise_data.id

  rule {
    id     = "replicate-enterprise-data-to-dr"
    status = "Enabled"

    filter {
      prefix = ""
    }

    destination {
      bucket        = "arn:aws:s3:::${local.name_prefix}-enterprise-data-dr"
      storage_class = "STANDARD_IA"

      encryption_configuration {
        replica_kms_key_id = "aws/s3"
      }
    }

    delete_marker_replication {
      status = "Enabled"
    }

    source_selection_criteria {
      sse_kms_encrypted_objects {
        status = "Enabled"
      }
    }
  }
}

resource "aws_s3_bucket_replication_configuration" "genomic_data_lake" {
  count = var.enable_cross_region_replication ? 1 : 0

  depends_on = [aws_s3_bucket_versioning.genomic_data_lake]

  role   = aws_iam_role.replication[0].arn
  bucket = aws_s3_bucket.genomic_data_lake.id

  rule {
    id     = "replicate-genomic-data-to-dr"
    status = "Enabled"

    filter {
      prefix = ""
    }

    destination {
      bucket        = "arn:aws:s3:::${local.name_prefix}-genomic-data-lake-dr"
      storage_class = "STANDARD_IA"

      encryption_configuration {
        replica_kms_key_id = "aws/s3"
      }
    }

    delete_marker_replication {
      status = "Enabled"
    }

    source_selection_criteria {
      sse_kms_encrypted_objects {
        status = "Enabled"
      }
    }
  }
}

# ── FSx Lustre File System (High-Performance GPU Training Data) ──────

resource "aws_security_group" "lustre" {
  name_prefix = "${local.name_prefix}-lustre-"
  vpc_id      = var.vpc_id
  description = "Security group for FSx Lustre file system"

  ingress {
    description = "Lustre client traffic"
    from_port   = 988
    to_port     = 988
    protocol    = "tcp"
    cidr_blocks = [data.aws_vpc.selected.cidr_block]
  }

  ingress {
    description = "Lustre client traffic range"
    from_port   = 1021
    to_port     = 1023
    protocol    = "tcp"
    cidr_blocks = [data.aws_vpc.selected.cidr_block]
  }

  egress {
    description = "Allow all outbound"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-lustre-sg"
  })

  lifecycle {
    create_before_destroy = true
  }
}

data "aws_vpc" "selected" {
  id = var.vpc_id
}

resource "aws_fsx_lustre_file_system" "high_performance" {
  storage_capacity            = var.lustre_capacity_gb
  subnet_ids                  = [var.subnet_ids[0]]
  deployment_type             = "PERSISTENT_2"
  per_unit_storage_throughput = 250
  security_group_ids          = [aws_security_group.lustre.id]
  storage_type                = "SSD"
  kms_key_id                  = aws_kms_key.storage_cmk.arn

  auto_import_policy    = "NEW_CHANGED_DELETED"
  imported_file_chunk_size = 1024

  log_configuration {
    level = "WARN_ERROR"
  }

  tags = merge(local.common_tags, {
    Name    = "${local.name_prefix}-lustre-hp"
    Purpose = "gpu-training-data"
  })
}

resource "aws_fsx_data_repository_association" "s3_to_lustre" {
  file_system_id       = aws_fsx_lustre_file_system.high_performance.id
  data_repository_path = "s3://${aws_s3_bucket.genomic_data_lake.id}/processed/"
  file_system_path     = "/genomic-data"
  batch_import_meta_data_on_create = true

  s3 {
    auto_export_policy {
      events = ["NEW", "CHANGED", "DELETED"]
    }

    auto_import_policy {
      events = ["NEW", "CHANGED", "DELETED"]
    }
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-lustre-dra"
  })
}

# ── EFS File System (Shared Model Artifacts) ─────────────────────────

resource "aws_security_group" "efs" {
  name_prefix = "${local.name_prefix}-efs-"
  vpc_id      = var.vpc_id
  description = "Security group for EFS shared model artifacts"

  ingress {
    description = "NFS from VPC"
    from_port   = 2049
    to_port     = 2049
    protocol    = "tcp"
    cidr_blocks = [data.aws_vpc.selected.cidr_block]
  }

  egress {
    description = "Allow all outbound"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-efs-sg"
  })

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_efs_file_system" "shared_models" {
  creation_token   = "${local.name_prefix}-shared-models"
  encrypted        = true
  kms_key_id       = aws_kms_key.storage_cmk.arn
  performance_mode = "maxIO"
  throughput_mode   = "provisioned"
  provisioned_throughput_in_mibps = var.efs_provisioned_throughput_mibps

  lifecycle_policy {
    transition_to_ia = "AFTER_30_DAYS"
  }

  lifecycle_policy {
    transition_to_primary_storage_class = "AFTER_1_ACCESS"
  }

  tags = merge(local.common_tags, {
    Name    = "${local.name_prefix}-shared-models"
    Purpose = "model-artifacts"
  })
}

resource "aws_efs_mount_target" "shared_models" {
  count = length(var.subnet_ids)

  file_system_id  = aws_efs_file_system.shared_models.id
  subnet_id       = var.subnet_ids[count.index]
  security_groups = [aws_security_group.efs.id]
}

resource "aws_efs_backup_policy" "shared_models" {
  file_system_id = aws_efs_file_system.shared_models.id

  backup_policy {
    status = "ENABLED"
  }
}

resource "aws_efs_file_system_policy" "shared_models" {
  file_system_id = aws_efs_file_system.shared_models.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "EnforceTLSOnly"
        Effect    = "Deny"
        Principal = "*"
        Action    = "*"
        Resource  = aws_efs_file_system.shared_models.arn
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      },
      {
        Sid       = "PreventRootAccess"
        Effect    = "Deny"
        Principal = "*"
        Action    = "*"
        Resource  = aws_efs_file_system.shared_models.arn
        Condition = {
          Bool = {
            "elasticfilesystem:AccessedViaMountTarget" = "false"
          }
        }
      },
    ]
  })
}
