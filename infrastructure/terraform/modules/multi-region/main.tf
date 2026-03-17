# ──────────────────────────────────────────────────────────────────────
# Multi-Region Deployment Module
# Provisions US-East-1 (primary) and EU-West-1 (secondary) resources
# for global latency-based routing, data replication, and failover.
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

# Provider aliases for multi-region resources
provider "aws" {
  alias  = "primary"
  region = var.primary_region
}

provider "aws" {
  alias  = "secondary"
  region = var.secondary_region
}

data "aws_caller_identity" "current" {
  provider = aws.primary
}

locals {
  name_prefix = "dgr-${var.environment}"
  account_id  = data.aws_caller_identity.current.account_id

  common_tags = {
    Project     = "deep-genome-codex"
    Environment = var.environment
    Component   = "multi-region"
    ManagedBy   = "terraform"
  }
}

# ── Global DynamoDB Table (Session & Config Replication) ─────────────

resource "aws_dynamodb_table" "global_sessions" {
  provider     = aws.primary
  name         = "${local.name_prefix}-global-sessions"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  attribute {
    name = "gsi1pk"
    type = "S"
  }

  attribute {
    name = "gsi1sk"
    type = "S"
  }

  global_secondary_index {
    name            = "GSI1"
    hash_key        = "gsi1pk"
    range_key       = "gsi1sk"
    projection_type = "ALL"
  }

  ttl {
    attribute_name = "ttl"
    enabled        = true
  }

  stream_enabled   = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  replica {
    region_name = var.secondary_region
    point_in_time_recovery {
      enabled = true
    }
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-global-sessions"
  })
}

resource "aws_dynamodb_table" "global_config" {
  provider     = aws.primary
  name         = "${local.name_prefix}-global-config"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "config_key"

  attribute {
    name = "config_key"
    type = "S"
  }

  stream_enabled   = true
  stream_view_type = "NEW_AND_OLD_IMAGES"

  replica {
    region_name = var.secondary_region
    point_in_time_recovery {
      enabled = true
    }
  }

  point_in_time_recovery {
    enabled = true
  }

  server_side_encryption {
    enabled = true
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-global-config"
  })
}

# ── Route53 Latency-Based Routing with Health Checks ─────────────────

resource "aws_route53_zone" "primary" {
  provider = aws.primary
  name     = var.domain_name
  tags     = local.common_tags
}

resource "aws_route53_health_check" "primary" {
  provider          = aws.primary
  fqdn              = "api.${var.primary_region}.${var.domain_name}"
  port              = 443
  type              = "HTTPS"
  resource_path     = "/health"
  failure_threshold = 3
  request_interval  = 10

  tags = merge(local.common_tags, {
    Name   = "${local.name_prefix}-primary-health"
    Region = var.primary_region
  })
}

resource "aws_route53_health_check" "secondary" {
  provider          = aws.primary
  fqdn              = "api.${var.secondary_region}.${var.domain_name}"
  port              = 443
  type              = "HTTPS"
  resource_path     = "/health"
  failure_threshold = 3
  request_interval  = 10

  tags = merge(local.common_tags, {
    Name   = "${local.name_prefix}-secondary-health"
    Region = var.secondary_region
  })
}

resource "aws_route53_record" "api_primary" {
  provider = aws.primary
  zone_id  = aws_route53_zone.primary.zone_id
  name     = "api.${var.domain_name}"
  type     = "A"

  set_identifier = "primary"

  latency_routing_policy {
    region = var.primary_region
  }

  alias {
    name                   = aws_cloudfront_distribution.global_cdn.domain_name
    zone_id                = aws_cloudfront_distribution.global_cdn.hosted_zone_id
    evaluate_target_health = true
  }

  health_check_id = aws_route53_health_check.primary.id
}

resource "aws_route53_record" "api_secondary" {
  provider = aws.primary
  zone_id  = aws_route53_zone.primary.zone_id
  name     = "api.${var.domain_name}"
  type     = "A"

  set_identifier = "secondary"

  latency_routing_policy {
    region = var.secondary_region
  }

  alias {
    name                   = aws_cloudfront_distribution.global_cdn.domain_name
    zone_id                = aws_cloudfront_distribution.global_cdn.hosted_zone_id
    evaluate_target_health = true
  }

  health_check_id = aws_route53_health_check.secondary.id
}

resource "aws_route53_record" "app" {
  provider = aws.primary
  zone_id  = aws_route53_zone.primary.zone_id
  name     = "app.${var.domain_name}"
  type     = "A"

  alias {
    name                   = aws_cloudfront_distribution.global_cdn.domain_name
    zone_id                = aws_cloudfront_distribution.global_cdn.hosted_zone_id
    evaluate_target_health = true
  }
}

# ── ACM Certificates ────────────────────────────────────────────────

resource "aws_acm_certificate" "primary" {
  provider          = aws.primary
  domain_name       = "*.${var.domain_name}"
  validation_method = "DNS"

  subject_alternative_names = [
    var.domain_name,
    "*.${var.domain_name}",
  ]

  lifecycle {
    create_before_destroy = true
  }

  tags = merge(local.common_tags, {
    Region = var.primary_region
  })
}

resource "aws_acm_certificate" "secondary" {
  provider          = aws.secondary
  domain_name       = "*.${var.domain_name}"
  validation_method = "DNS"

  subject_alternative_names = [
    var.domain_name,
    "*.${var.domain_name}",
  ]

  lifecycle {
    create_before_destroy = true
  }

  tags = merge(local.common_tags, {
    Region = var.secondary_region
  })
}

resource "aws_route53_record" "primary_cert_validation" {
  provider = aws.primary
  for_each = {
    for dvo in aws_acm_certificate.primary.domain_validation_options : dvo.domain_name => {
      name   = dvo.resource_record_name
      record = dvo.resource_record_value
      type   = dvo.resource_record_type
    }
  }

  zone_id = aws_route53_zone.primary.zone_id
  name    = each.value.name
  type    = each.value.type
  records = [each.value.record]
  ttl     = 60
}

resource "aws_acm_certificate_validation" "primary" {
  provider                = aws.primary
  certificate_arn         = aws_acm_certificate.primary.arn
  validation_record_fqdns = [for record in aws_route53_record.primary_cert_validation : record.fqdn]
}

resource "aws_acm_certificate_validation" "secondary" {
  provider                = aws.secondary
  certificate_arn         = aws_acm_certificate.secondary.arn
  validation_record_fqdns = [for record in aws_route53_record.primary_cert_validation : record.fqdn]
}

# ── S3 Cross-Region Replication ──────────────────────────────────────

resource "aws_s3_bucket" "primary_data" {
  provider = aws.primary
  bucket   = "${local.name_prefix}-data-${var.primary_region}"
  tags     = merge(local.common_tags, { Region = var.primary_region })
}

resource "aws_s3_bucket_versioning" "primary_data" {
  provider = aws.primary
  bucket   = aws_s3_bucket.primary_data.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "primary_data" {
  provider = aws.primary
  bucket   = aws_s3_bucket.primary_data.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "primary_data" {
  provider                = aws.primary
  bucket                  = aws_s3_bucket.primary_data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket" "secondary_data" {
  provider = aws.secondary
  bucket   = "${local.name_prefix}-data-${var.secondary_region}"
  tags     = merge(local.common_tags, { Region = var.secondary_region })
}

resource "aws_s3_bucket_versioning" "secondary_data" {
  provider = aws.secondary
  bucket   = aws_s3_bucket.secondary_data.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "secondary_data" {
  provider = aws.secondary
  bucket   = aws_s3_bucket.secondary_data.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_public_access_block" "secondary_data" {
  provider                = aws.secondary
  bucket                  = aws_s3_bucket.secondary_data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_iam_role" "replication" {
  provider = aws.primary
  name     = "${local.name_prefix}-s3-replication-role"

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
  provider = aws.primary
  name     = "${local.name_prefix}-s3-replication-policy"
  role     = aws_iam_role.replication.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:GetReplicationConfiguration",
          "s3:ListBucket",
        ]
        Resource = [aws_s3_bucket.primary_data.arn]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObjectVersionForReplication",
          "s3:GetObjectVersionAcl",
          "s3:GetObjectVersionTagging",
        ]
        Resource = ["${aws_s3_bucket.primary_data.arn}/*"]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:ReplicateObject",
          "s3:ReplicateDelete",
          "s3:ReplicateTags",
        ]
        Resource = ["${aws_s3_bucket.secondary_data.arn}/*"]
      }
    ]
  })
}

resource "aws_s3_bucket_replication_configuration" "primary_to_secondary" {
  provider   = aws.primary
  depends_on = [aws_s3_bucket_versioning.primary_data, aws_s3_bucket_versioning.secondary_data]
  role       = aws_iam_role.replication.arn
  bucket     = aws_s3_bucket.primary_data.id

  rule {
    id     = "replicate-all"
    status = "Enabled"

    filter {
      prefix = ""
    }

    destination {
      bucket        = aws_s3_bucket.secondary_data.arn
      storage_class = "STANDARD_IA"

      encryption_configuration {
        replica_kms_key_id = "aws/s3"
      }
    }

    delete_marker_replication {
      status = "Enabled"
    }
  }
}

# ── Aurora Global Database (PostgreSQL) ──────────────────────────────

resource "aws_rds_global_cluster" "main" {
  provider                  = aws.primary
  global_cluster_identifier = "${local.name_prefix}-global-pg"
  engine                    = "aurora-postgresql"
  engine_version            = "16.4"
  database_name             = "deep_genome"
  storage_encrypted         = true
  deletion_protection       = var.environment == "production"
}

resource "aws_rds_cluster" "primary" {
  provider                  = aws.primary
  cluster_identifier        = "${local.name_prefix}-aurora-primary"
  global_cluster_identifier = aws_rds_global_cluster.main.id
  engine                    = aws_rds_global_cluster.main.engine
  engine_version            = aws_rds_global_cluster.main.engine_version
  database_name             = "deep_genome"
  master_username           = "dgr_admin"
  manage_master_user_password = true

  db_subnet_group_name   = var.primary_db_subnet_group_name
  vpc_security_group_ids = [var.primary_db_security_group_id]

  backup_retention_period      = 35
  preferred_backup_window      = "03:00-04:00"
  preferred_maintenance_window = "Mon:04:00-Mon:05:00"
  storage_encrypted            = true
  deletion_protection          = var.environment == "production"
  skip_final_snapshot          = var.environment != "production"

  serverlessv2_scaling_configuration {
    min_capacity = 2
    max_capacity = 64
  }

  tags = merge(local.common_tags, {
    Role   = "primary"
    Region = var.primary_region
  })
}

resource "aws_rds_cluster_instance" "primary_instances" {
  provider             = aws.primary
  count                = var.primary_db_instance_count
  identifier           = "${local.name_prefix}-aurora-primary-${count.index}"
  cluster_identifier   = aws_rds_cluster.primary.id
  instance_class       = "db.serverless"
  engine               = aws_rds_cluster.primary.engine
  engine_version       = aws_rds_cluster.primary.engine_version
  publicly_accessible  = false

  performance_insights_enabled = true

  tags = merge(local.common_tags, {
    Role   = "primary"
    Region = var.primary_region
  })
}

resource "aws_rds_cluster" "secondary" {
  provider                  = aws.secondary
  cluster_identifier        = "${local.name_prefix}-aurora-secondary"
  global_cluster_identifier = aws_rds_global_cluster.main.id
  engine                    = aws_rds_global_cluster.main.engine
  engine_version            = aws_rds_global_cluster.main.engine_version

  db_subnet_group_name   = var.secondary_db_subnet_group_name
  vpc_security_group_ids = [var.secondary_db_security_group_id]

  backup_retention_period      = 35
  preferred_backup_window      = "03:00-04:00"
  preferred_maintenance_window = "Tue:04:00-Tue:05:00"
  storage_encrypted            = true
  skip_final_snapshot          = var.environment != "production"

  serverlessv2_scaling_configuration {
    min_capacity = 1
    max_capacity = 32
  }

  depends_on = [aws_rds_cluster.primary]

  tags = merge(local.common_tags, {
    Role   = "secondary"
    Region = var.secondary_region
  })

  lifecycle {
    ignore_changes = [
      master_username,
      master_password,
      manage_master_user_password,
      database_name,
    ]
  }
}

resource "aws_rds_cluster_instance" "secondary_instances" {
  provider             = aws.secondary
  count                = var.secondary_db_instance_count
  identifier           = "${local.name_prefix}-aurora-secondary-${count.index}"
  cluster_identifier   = aws_rds_cluster.secondary.id
  instance_class       = "db.serverless"
  engine               = aws_rds_cluster.secondary.engine
  engine_version       = aws_rds_cluster.secondary.engine_version
  publicly_accessible  = false

  performance_insights_enabled = true

  tags = merge(local.common_tags, {
    Role   = "secondary-reader"
    Region = var.secondary_region
  })
}

# ── ElastiCache Global Datastore (Redis) ─────────────────────────────

resource "aws_elasticache_global_replication_group" "redis" {
  provider                         = aws.primary
  global_replication_group_id_suffix = "${var.environment}-dgr"
  primary_replication_group_id     = aws_elasticache_replication_group.primary_redis.id
  global_replication_group_description = "DGR ${var.environment} global Redis cache"
}

resource "aws_elasticache_subnet_group" "primary_redis" {
  provider   = aws.primary
  name       = "${local.name_prefix}-redis-primary"
  subnet_ids = var.primary_redis_subnet_ids
  tags       = local.common_tags
}

resource "aws_elasticache_subnet_group" "secondary_redis" {
  provider   = aws.secondary
  name       = "${local.name_prefix}-redis-secondary"
  subnet_ids = var.secondary_redis_subnet_ids
  tags       = local.common_tags
}

resource "aws_elasticache_replication_group" "primary_redis" {
  provider                   = aws.primary
  replication_group_id       = "${local.name_prefix}-redis-primary"
  description                = "DGR primary Redis cluster"
  node_type                  = var.redis_node_type
  num_cache_clusters         = 2
  automatic_failover_enabled = true
  multi_az_enabled           = true
  at_rest_encryption_enabled = true
  transit_encryption_enabled = true
  subnet_group_name          = aws_elasticache_subnet_group.primary_redis.name
  security_group_ids         = [var.primary_redis_security_group_id]
  engine_version             = "7.1"
  port                       = 6379
  parameter_group_name       = "default.redis7"

  tags = merge(local.common_tags, {
    Role   = "primary"
    Region = var.primary_region
  })
}

resource "aws_elasticache_replication_group" "secondary_redis" {
  provider                       = aws.secondary
  replication_group_id           = "${local.name_prefix}-redis-secondary"
  description                    = "DGR secondary Redis cluster"
  global_replication_group_id    = aws_elasticache_global_replication_group.redis.global_replication_group_id
  num_cache_clusters             = 1
  automatic_failover_enabled     = true
  subnet_group_name              = aws_elasticache_subnet_group.secondary_redis.name
  security_group_ids             = [var.secondary_redis_security_group_id]

  tags = merge(local.common_tags, {
    Role   = "secondary"
    Region = var.secondary_region
  })
}

# ── CloudFront Distribution (Multi-Origin Failover) ─────────────────

resource "aws_cloudfront_origin_access_identity" "main" {
  provider = aws.primary
  comment  = "DGR ${var.environment} static assets OAI"
}

resource "aws_cloudfront_distribution" "global_cdn" {
  provider        = aws.primary
  enabled         = true
  is_ipv6_enabled = true
  http_version    = "http2and3"
  price_class     = "PriceClass_All"
  comment         = "DGR ${var.environment} global CDN"

  aliases = [
    var.domain_name,
    "app.${var.domain_name}",
    "api.${var.domain_name}",
  ]

  viewer_certificate {
    acm_certificate_arn      = aws_acm_certificate.primary.arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }

  # Primary API origin
  origin {
    domain_name = "api.${var.primary_region}.${var.domain_name}"
    origin_id   = "primary-api"

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  # Secondary API origin (failover)
  origin {
    domain_name = "api.${var.secondary_region}.${var.domain_name}"
    origin_id   = "secondary-api"

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
    }
  }

  # S3 origin for static assets
  origin {
    domain_name = aws_s3_bucket.primary_data.bucket_regional_domain_name
    origin_id   = "s3-assets"

    s3_origin_config {
      origin_access_identity = aws_cloudfront_origin_access_identity.main.cloudfront_access_identity_path
    }
  }

  # Origin group with failover
  origin_group {
    origin_id = "api-failover-group"

    failover_criteria {
      status_codes = [500, 502, 503, 504]
    }

    member {
      origin_id = "primary-api"
    }

    member {
      origin_id = "secondary-api"
    }
  }

  # API behavior with failover
  ordered_cache_behavior {
    path_pattern           = "/api/*"
    allowed_methods        = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "api-failover-group"
    viewer_protocol_policy = "https-only"
    compress               = true

    forwarded_values {
      query_string = true
      headers      = ["Authorization", "Content-Type", "Accept", "X-Org-ID"]

      cookies {
        forward = "none"
      }
    }

    min_ttl     = 0
    default_ttl = 0
    max_ttl     = 0
  }

  # Static assets
  ordered_cache_behavior {
    path_pattern           = "/static/*"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "s3-assets"
    viewer_protocol_policy = "https-only"
    compress               = true

    forwarded_values {
      query_string = false
      cookies {
        forward = "none"
      }
    }

    min_ttl     = 0
    default_ttl = 86400
    max_ttl     = 31536000
  }

  # Default behavior (app)
  default_cache_behavior {
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "primary-api"
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    forwarded_values {
      query_string = true
      cookies {
        forward = "all"
      }
    }

    min_ttl     = 0
    default_ttl = 0
    max_ttl     = 0
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-global-cdn"
  })
}
