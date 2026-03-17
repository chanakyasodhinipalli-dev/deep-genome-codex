# ─────────────────────────────────────────────────────────────────────────────
# CloudFront CDN module for Deep Genome Research
# Serves the Next.js frontend: S3 origin for static assets, ALB origin for SSR.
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

variable "domain_name" {
  description = "Primary domain name for the CloudFront distribution (e.g. app.deepgenome.ai)"
  type        = string
}

variable "domain_aliases" {
  description = "Additional domain aliases (CNAMEs) for the distribution"
  type        = list(string)
  default     = []
}

variable "acm_certificate_arn" {
  description = "ARN of the ACM certificate for TLS (must be in us-east-1)"
  type        = string
}

variable "alb_dns_name" {
  description = "DNS name of the ALB serving SSR and API traffic"
  type        = string
}

variable "s3_bucket_domain" {
  description = "Regional domain name of the S3 bucket for static assets"
  type        = string
}

variable "s3_bucket_id" {
  description = "ID of the S3 bucket for static assets (used in OAC policy)"
  type        = string
}

variable "waf_web_acl_id" {
  description = "ARN of the WAF WebACL to associate with CloudFront"
  type        = string
  default     = ""
}

variable "logging_bucket_domain" {
  description = "Domain name of the S3 bucket for CloudFront access logs"
  type        = string
}

variable "logging_prefix" {
  description = "Prefix for CloudFront access log objects"
  type        = string
  default     = "cloudfront/"
}

variable "price_class" {
  description = "CloudFront price class"
  type        = string
  default     = "PriceClass_All"
}

variable "tags" {
  description = "Additional tags for all resources"
  type        = map(string)
  default     = {}
}

# ── locals ───────────────────────────────────────────────────────────────────

locals {
  s3_origin_id  = "${var.project_name}-${var.environment}-s3-static"
  alb_origin_id = "${var.project_name}-${var.environment}-alb-ssr"

  all_aliases = distinct(concat([var.domain_name], var.domain_aliases))

  default_tags = merge(var.tags, {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
  })
}

# ── Origin Access Control (S3) ───────────────────────────────────────────────

resource "aws_cloudfront_origin_access_control" "s3" {
  name                              = "${var.project_name}-${var.environment}-s3-oac"
  description                       = "OAC for S3 static assets"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

# ── S3 bucket policy allowing CloudFront OAC ────────────────────────────────

data "aws_caller_identity" "current" {}

resource "aws_s3_bucket_policy" "allow_cloudfront" {
  bucket = var.s3_bucket_id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "AllowCloudFrontServicePrincipal"
        Effect = "Allow"
        Principal = {
          Service = "cloudfront.amazonaws.com"
        }
        Action   = "s3:GetObject"
        Resource = "arn:aws:s3:::${var.s3_bucket_id}/*"
        Condition = {
          StringEquals = {
            "AWS:SourceArn" = aws_cloudfront_distribution.main.arn
          }
        }
      }
    ]
  })
}

# ── CloudFront Response Headers Policy ──────────────────────────────────────

resource "aws_cloudfront_response_headers_policy" "security" {
  name = "${var.project_name}-${var.environment}-security-headers"

  security_headers_config {
    content_type_options {
      override = true
    }
    frame_options {
      frame_option = "DENY"
      override     = true
    }
    referrer_policy {
      referrer_policy = "strict-origin-when-cross-origin"
      override        = true
    }
    strict_transport_security {
      access_control_max_age_sec = 63072000
      include_subdomains         = true
      preload                    = true
      override                   = true
    }
    xss_protection {
      mode_block = true
      protection = true
      override   = true
    }
  }
}

# ── CloudFront Distribution ─────────────────────────────────────────────────

resource "aws_cloudfront_distribution" "main" {
  enabled             = true
  is_ipv6_enabled     = true
  comment             = "${var.project_name} ${var.environment} — Next.js frontend"
  default_root_object = "index.html"
  aliases             = local.all_aliases
  price_class         = var.price_class
  web_acl_id          = var.waf_web_acl_id != "" ? var.waf_web_acl_id : null
  http_version        = "http2and3"

  # ── S3 origin (static assets) ─────────────────────────────────────────
  origin {
    domain_name              = var.s3_bucket_domain
    origin_id                = local.s3_origin_id
    origin_access_control_id = aws_cloudfront_origin_access_control.s3.id
  }

  # ── ALB origin (SSR / API) ────────────────────────────────────────────
  origin {
    domain_name = var.alb_dns_name
    origin_id   = local.alb_origin_id

    custom_origin_config {
      http_port              = 80
      https_port             = 443
      origin_protocol_policy = "https-only"
      origin_ssl_protocols   = ["TLSv1.2"]
      origin_read_timeout    = 60
    }
  }

  # ── Default cache behavior (short cache, 1 hour) ─────────────────────
  default_cache_behavior {
    allowed_methods            = ["GET", "HEAD", "OPTIONS"]
    cached_methods             = ["GET", "HEAD"]
    target_origin_id           = local.alb_origin_id
    viewer_protocol_policy     = "redirect-to-https"
    compress                   = true
    response_headers_policy_id = aws_cloudfront_response_headers_policy.security.id

    min_ttl     = 0
    default_ttl = 3600
    max_ttl     = 3600

    forwarded_values {
      query_string = true
      headers      = ["Host", "Origin", "Accept-Language"]

      cookies {
        forward = "whitelist"
        whitelisted_names = [
          "next-auth.session-token",
          "__Secure-next-auth.session-token",
        ]
      }
    }
  }

  # ── /api/* — no cache, pass through to ALB ────────────────────────────
  ordered_cache_behavior {
    path_pattern               = "/api/*"
    allowed_methods            = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods             = ["GET", "HEAD"]
    target_origin_id           = local.alb_origin_id
    viewer_protocol_policy     = "redirect-to-https"
    compress                   = true
    response_headers_policy_id = aws_cloudfront_response_headers_policy.security.id

    min_ttl     = 0
    default_ttl = 0
    max_ttl     = 0

    forwarded_values {
      query_string = true
      headers      = ["*"]

      cookies {
        forward = "all"
      }
    }
  }

  # ── /_next/static/* — immutable, long cache (1 year) ──────────────────
  ordered_cache_behavior {
    path_pattern           = "/_next/static/*"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = local.s3_origin_id
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    min_ttl     = 31536000
    default_ttl = 31536000
    max_ttl     = 31536000

    forwarded_values {
      query_string = false

      cookies {
        forward = "none"
      }
    }
  }

  # ── /assets/* — moderate cache (1 day) ────────────────────────────────
  ordered_cache_behavior {
    path_pattern           = "/assets/*"
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = local.s3_origin_id
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    min_ttl     = 0
    default_ttl = 86400
    max_ttl     = 86400

    forwarded_values {
      query_string = false

      cookies {
        forward = "none"
      }
    }
  }

  # ── TLS configuration ────────────────────────────────────────────────
  viewer_certificate {
    acm_certificate_arn      = var.acm_certificate_arn
    ssl_support_method       = "sni-only"
    minimum_protocol_version = "TLSv1.2_2021"
  }

  # ── Geo-restriction: disabled (global access) ────────────────────────
  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  # ── Custom error responses (SPA routing) ──────────────────────────────
  custom_error_response {
    error_code            = 403
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 10
  }

  custom_error_response {
    error_code            = 404
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 10
  }

  # ── Access logging ───────────────────────────────────────────────────
  logging_config {
    include_cookies = false
    bucket          = var.logging_bucket_domain
    prefix          = var.logging_prefix
  }

  tags = merge(local.default_tags, {
    Name = "${var.project_name}-${var.environment}-cdn"
  })
}

# ── outputs.tf ───────────────────────────────────────────────────────────────

output "distribution_id" {
  description = "CloudFront distribution ID"
  value       = aws_cloudfront_distribution.main.id
}

output "distribution_arn" {
  description = "CloudFront distribution ARN"
  value       = aws_cloudfront_distribution.main.arn
}

output "domain_name" {
  description = "CloudFront distribution domain name (e.g. d111111abcdef8.cloudfront.net)"
  value       = aws_cloudfront_distribution.main.domain_name
}

output "hosted_zone_id" {
  description = "CloudFront Route 53 hosted zone ID (always Z2FDTNDATAQYW2)"
  value       = aws_cloudfront_distribution.main.hosted_zone_id
}

output "oac_id" {
  description = "Origin Access Control ID"
  value       = aws_cloudfront_origin_access_control.s3.id
}
