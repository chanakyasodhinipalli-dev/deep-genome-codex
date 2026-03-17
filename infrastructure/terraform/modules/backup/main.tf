# ─────────────────────────────────────────────────────────────────────────────
# AWS Backup module for Deep Genome Research — Disaster Recovery
#
# Recovery objectives:
#   RTO (Recovery Time Objective):  4 hours
#   RPO (Recovery Point Objective): 24 hours
#
# Backup strategy:
#   RDS  — daily snapshots, 30-day retention, cross-region copy
#   S3   — weekly backups, 90-day retention
#   EBS  — daily snapshots, 14-day retention
# ─────────────────────────────────────────────────────────────────────────────

# ── variables.tf ─────────────────────────────────────────────────────────────

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "dgr"
}

variable "environment" {
  description = "Deployment environment (dev, staging, production)"
  type        = string
}

variable "kms_key_arn" {
  description = "ARN of the KMS key used to encrypt the backup vault"
  type        = string
}

variable "cross_region_kms_key_arn" {
  description = "ARN of the KMS key in the cross-region vault for encrypted copies"
  type        = string
  default     = ""
}

variable "rds_retention_days" {
  description = "Number of days to retain RDS backups"
  type        = number
  default     = 30
}

variable "s3_retention_days" {
  description = "Number of days to retain S3 backups"
  type        = number
  default     = 90
}

variable "ebs_retention_days" {
  description = "Number of days to retain EBS snapshots"
  type        = number
  default     = 14
}

variable "cross_region" {
  description = "AWS region for cross-region backup copies (empty string disables cross-region copy)"
  type        = string
  default     = "us-west-2"
}

variable "cross_region_retention_days" {
  description = "Number of days to retain cross-region backup copies"
  type        = number
  default     = 30
}

variable "backup_schedule_rds" {
  description = "Cron expression for RDS backup schedule (UTC)"
  type        = string
  default     = "cron(0 3 * * ? *)"
}

variable "backup_schedule_s3" {
  description = "Cron expression for S3 backup schedule (UTC)"
  type        = string
  default     = "cron(0 4 ? * SUN *)"
}

variable "backup_schedule_ebs" {
  description = "Cron expression for EBS backup schedule (UTC)"
  type        = string
  default     = "cron(0 2 * * ? *)"
}

variable "backup_window_minutes" {
  description = "Backup completion window in minutes"
  type        = number
  default     = 480
}

variable "tags" {
  description = "Additional tags for all resources"
  type        = map(string)
  default     = {}
}

# ── locals ───────────────────────────────────────────────────────────────────

locals {
  name_prefix = "${var.project_name}-${var.environment}"

  default_tags = merge(var.tags, {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
  })

  enable_cross_region = var.cross_region != ""
}

# ── Backup Vault ─────────────────────────────────────────────────────────────

resource "aws_backup_vault" "main" {
  name        = "${local.name_prefix}-backup-vault"
  kms_key_arn = var.kms_key_arn

  tags = merge(local.default_tags, {
    Name = "${local.name_prefix}-backup-vault"
  })
}

# ── Backup Vault Lock (production only) ─────────────────────────────────────

resource "aws_backup_vault_lock_configuration" "main" {
  count = var.environment == "production" ? 1 : 0

  backup_vault_name   = aws_backup_vault.main.name
  min_retention_days  = 7
  max_retention_days  = 365
  changeable_for_days = 3
}

# ── IAM Role for AWS Backup ─────────────────────────────────────────────────

data "aws_iam_policy_document" "backup_assume_role" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["backup.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "backup" {
  name               = "${local.name_prefix}-backup-role"
  assume_role_policy = data.aws_iam_policy_document.backup_assume_role.json

  tags = merge(local.default_tags, {
    Name = "${local.name_prefix}-backup-role"
  })
}

resource "aws_iam_role_policy_attachment" "backup_service" {
  role       = aws_iam_role.backup.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSBackupServiceRolePolicyForBackup"
}

resource "aws_iam_role_policy_attachment" "backup_restores" {
  role       = aws_iam_role.backup.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSBackupServiceRolePolicyForRestores"
}

resource "aws_iam_role_policy_attachment" "backup_s3" {
  role       = aws_iam_role.backup.name
  policy_arn = "arn:aws:iam::aws:policy/AWSBackupServiceRolePolicyForS3Backup"
}

resource "aws_iam_role_policy_attachment" "restore_s3" {
  role       = aws_iam_role.backup.name
  policy_arn = "arn:aws:iam::aws:policy/AWSBackupServiceRolePolicyForS3Restore"
}

# ── Backup Plan: RDS (daily, 30-day retention, cross-region copy) ────────────

resource "aws_backup_plan" "rds" {
  name = "${local.name_prefix}-rds-backup-plan"

  rule {
    rule_name         = "daily-rds-backup"
    target_vault_name = aws_backup_vault.main.name
    schedule          = var.backup_schedule_rds
    start_window      = 60
    completion_window = var.backup_window_minutes

    lifecycle {
      delete_after = var.rds_retention_days
    }

    dynamic "copy_action" {
      for_each = local.enable_cross_region ? [1] : []

      content {
        destination_vault_arn = "arn:aws:backup:${var.cross_region}:${data.aws_caller_identity.current.account_id}:backup-vault:${local.name_prefix}-backup-vault-replica"

        lifecycle {
          delete_after = var.cross_region_retention_days
        }
      }
    }

    recovery_point_tags = merge(local.default_tags, {
      BackupType = "rds-daily"
    })
  }

  advanced_backup_setting {
    backup_options = {
      WindowsVSS = "disabled"
    }
    resource_type = "RDS"
  }

  tags = merge(local.default_tags, {
    Name = "${local.name_prefix}-rds-backup-plan"
  })
}

# ── Backup Plan: S3 (weekly, 90-day retention) ──────────────────────────────

resource "aws_backup_plan" "s3" {
  name = "${local.name_prefix}-s3-backup-plan"

  rule {
    rule_name         = "weekly-s3-backup"
    target_vault_name = aws_backup_vault.main.name
    schedule          = var.backup_schedule_s3
    start_window      = 60
    completion_window = var.backup_window_minutes

    lifecycle {
      delete_after = var.s3_retention_days
    }

    recovery_point_tags = merge(local.default_tags, {
      BackupType = "s3-weekly"
    })
  }

  tags = merge(local.default_tags, {
    Name = "${local.name_prefix}-s3-backup-plan"
  })
}

# ── Backup Plan: EBS (daily, 14-day retention) ──────────────────────────────

resource "aws_backup_plan" "ebs" {
  name = "${local.name_prefix}-ebs-backup-plan"

  rule {
    rule_name         = "daily-ebs-backup"
    target_vault_name = aws_backup_vault.main.name
    schedule          = var.backup_schedule_ebs
    start_window      = 60
    completion_window = var.backup_window_minutes

    lifecycle {
      delete_after = var.ebs_retention_days
    }

    recovery_point_tags = merge(local.default_tags, {
      BackupType = "ebs-daily"
    })
  }

  tags = merge(local.default_tags, {
    Name = "${local.name_prefix}-ebs-backup-plan"
  })
}

# ── Data source for account ID (used in cross-region vault ARN) ─────────────

data "aws_caller_identity" "current" {}

# ── Backup Selection: RDS ───────────────────────────────────────────────────

resource "aws_backup_selection" "rds" {
  name         = "${local.name_prefix}-rds-selection"
  plan_id      = aws_backup_plan.rds.id
  iam_role_arn = aws_iam_role.backup.arn

  selection_tag {
    type  = "STRINGEQUALS"
    key   = "BackupPolicy"
    value = "rds"
  }

  selection_tag {
    type  = "STRINGEQUALS"
    key   = "Project"
    value = var.project_name
  }
}

# ── Backup Selection: S3 ───────────────────────────────────────────────────

resource "aws_backup_selection" "s3" {
  name         = "${local.name_prefix}-s3-selection"
  plan_id      = aws_backup_plan.s3.id
  iam_role_arn = aws_iam_role.backup.arn

  selection_tag {
    type  = "STRINGEQUALS"
    key   = "BackupPolicy"
    value = "s3"
  }

  selection_tag {
    type  = "STRINGEQUALS"
    key   = "Project"
    value = var.project_name
  }
}

# ── Backup Selection: EBS ──────────────────────────────────────────────────

resource "aws_backup_selection" "ebs" {
  name         = "${local.name_prefix}-ebs-selection"
  plan_id      = aws_backup_plan.ebs.id
  iam_role_arn = aws_iam_role.backup.arn

  selection_tag {
    type  = "STRINGEQUALS"
    key   = "BackupPolicy"
    value = "ebs"
  }

  selection_tag {
    type  = "STRINGEQUALS"
    key   = "Project"
    value = var.project_name
  }
}

# ── SNS Topic for Backup Notifications ──────────────────────────────────────

resource "aws_sns_topic" "backup_notifications" {
  name = "${local.name_prefix}-backup-notifications"

  tags = merge(local.default_tags, {
    Name = "${local.name_prefix}-backup-notifications"
  })
}

resource "aws_backup_vault_notifications" "main" {
  backup_vault_name   = aws_backup_vault.main.name
  sns_topic_arn       = aws_sns_topic.backup_notifications.arn
  backup_vault_events = [
    "BACKUP_JOB_FAILED",
    "COPY_JOB_FAILED",
    "RESTORE_JOB_COMPLETED",
    "RESTORE_JOB_FAILED",
  ]
}

# ── outputs.tf ───────────────────────────────────────────────────────────────

output "vault_arn" {
  description = "ARN of the AWS Backup vault"
  value       = aws_backup_vault.main.arn
}

output "vault_name" {
  description = "Name of the AWS Backup vault"
  value       = aws_backup_vault.main.name
}

output "rds_plan_id" {
  description = "ID of the RDS backup plan"
  value       = aws_backup_plan.rds.id
}

output "s3_plan_id" {
  description = "ID of the S3 backup plan"
  value       = aws_backup_plan.s3.id
}

output "ebs_plan_id" {
  description = "ID of the EBS backup plan"
  value       = aws_backup_plan.ebs.id
}

output "backup_role_arn" {
  description = "ARN of the IAM role used by AWS Backup"
  value       = aws_iam_role.backup.arn
}

output "notification_topic_arn" {
  description = "ARN of the SNS topic for backup notifications"
  value       = aws_sns_topic.backup_notifications.arn
}
