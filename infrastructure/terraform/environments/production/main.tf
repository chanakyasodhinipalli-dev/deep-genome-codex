terraform {
  required_version = ">= 1.7.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.0"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }

  backend "s3" {
    bucket         = "deep-genome-research-terraform-state"
    key            = "production/terraform.tfstate"
    region         = "us-east-1"
    dynamodb_table = "deep-genome-research-terraform-locks"
    encrypt        = true
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.project_name
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

provider "kubernetes" {
  host                   = module.eks.cluster_endpoint
  cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority)
  exec {
    api_version = "client.authentication.k8s.io/v1beta1"
    command     = "aws"
    args        = ["eks", "get-token", "--cluster-name", module.eks.cluster_name]
  }
}

provider "helm" {
  kubernetes {
    host                   = module.eks.cluster_endpoint
    cluster_ca_certificate = base64decode(module.eks.cluster_certificate_authority)
    exec {
      api_version = "client.authentication.k8s.io/v1beta1"
      command     = "aws"
      args        = ["eks", "get-token", "--cluster-name", module.eks.cluster_name]
    }
  }
}

module "eks" {
  source = "../../modules/eks"

  project_name        = var.project_name
  environment         = var.environment
  vpc_cidr            = var.vpc_cidr
  cluster_version     = var.eks_cluster_version
  node_instance_types = ["m6i.xlarge", "m6a.xlarge"]
  node_desired_size   = 5
  node_min_size       = 3
  node_max_size       = 15

  tags = var.tags
}

module "rds" {
  source = "../../modules/rds"

  project_name          = var.project_name
  environment           = var.environment
  vpc_id                = module.eks.vpc_id
  subnet_ids            = module.eks.private_subnet_ids
  eks_security_group_id = module.eks.cluster_security_group_id
  instance_class        = "db.r6g.xlarge"
  db_name               = var.db_name
  db_username           = var.db_username

  tags = var.tags
}

module "redis" {
  source = "../../modules/redis"

  project_name          = var.project_name
  environment           = var.environment
  vpc_id                = module.eks.vpc_id
  subnet_ids            = module.eks.private_subnet_ids
  eks_security_group_id = module.eks.cluster_security_group_id
  node_type             = "cache.r6g.xlarge"
  num_cache_clusters    = 3

  tags = var.tags
}

module "elasticsearch" {
  source = "../../modules/elasticsearch"

  project_name          = var.project_name
  environment           = var.environment
  vpc_id                = module.eks.vpc_id
  subnet_ids            = module.eks.private_subnet_ids
  eks_security_group_id = module.eks.cluster_security_group_id
  instance_type         = "r6g.large.search"
  instance_count        = 3
  ebs_volume_size       = 200

  tags = var.tags
}

module "s3" {
  source = "../../modules/s3"

  project_name         = var.project_name
  environment          = var.environment
  cors_allowed_origins = ["https://app.deepgenomeresearch.com", "https://deepgenomeresearch.com"]

  tags = var.tags
}

module "qdrant" {
  source = "../../modules/qdrant"

  project_name  = var.project_name
  environment   = var.environment
  namespace     = "deep-genome"
  replica_count = 3
  storage_size  = "100Gi"

  tags = var.tags

  depends_on = [module.eks]
}

module "gpu" {
  source = "../../modules/gpu"

  project_name       = var.project_name
  environment        = var.environment
  cluster_name       = module.eks.cluster_name
  cluster_version    = var.eks_cluster_version
  node_role_arn      = module.eks.node_role_arn
  subnet_ids         = module.eks.private_subnet_ids
  gpu_instance_types = ["p3.2xlarge", "g5.2xlarge"]
  gpu_desired_size   = 1
  gpu_min_size       = 0
  gpu_max_size       = 4

  tags = var.tags
}

# ── Phase 3: CDN (CloudFront) ────────────────────────────────────────

module "cloudfront" {
  source = "../../modules/cloudfront"

  project_name        = var.project_name
  environment         = var.environment
  domain_name         = "app.deepgenomeresearch.com"
  acm_certificate_arn = var.acm_certificate_arn
  alb_dns_name        = module.eks.alb_dns_name
  s3_bucket_domain    = module.s3.static_bucket_domain
  waf_web_acl_id      = ""

  tags = var.tags
}

# ── Phase 3: Disaster Recovery (AWS Backup) ──────────────────────────

module "backup" {
  source = "../../modules/backup"

  project_name   = var.project_name
  environment    = var.environment
  kms_key_arn    = module.rds.kms_key_arn
  retention_days = 30
  cross_region   = "us-west-2"

  tags = var.tags
}

output "cloudfront_domain" {
  value = module.cloudfront.domain_name
}

output "backup_vault_arn" {
  value = module.backup.vault_arn
}

output "eks_cluster_endpoint" {
  value = module.eks.cluster_endpoint
}

output "eks_cluster_name" {
  value = module.eks.cluster_name
}

output "rds_endpoint" {
  value = module.rds.endpoint
}

output "redis_endpoint" {
  value = module.redis.primary_endpoint
}

output "s3_bucket_names" {
  value = module.s3.bucket_names
}

output "vpc_id" {
  value = module.eks.vpc_id
}
