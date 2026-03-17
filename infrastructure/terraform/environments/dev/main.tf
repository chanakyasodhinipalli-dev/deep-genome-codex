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
  node_instance_types = ["t3.large"]
  node_desired_size   = 2
  node_min_size       = 1
  node_max_size       = 4

  tags = var.tags
}

module "rds" {
  source = "../../modules/rds"

  project_name          = var.project_name
  environment           = var.environment
  vpc_id                = module.eks.vpc_id
  subnet_ids            = module.eks.private_subnet_ids
  eks_security_group_id = module.eks.cluster_security_group_id
  instance_class        = "db.t4g.medium"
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
  node_type             = "cache.t4g.medium"
  num_cache_clusters    = 1

  tags = var.tags
}

module "elasticsearch" {
  source = "../../modules/elasticsearch"

  project_name          = var.project_name
  environment           = var.environment
  vpc_id                = module.eks.vpc_id
  subnet_ids            = module.eks.private_subnet_ids
  eks_security_group_id = module.eks.cluster_security_group_id
  instance_type         = "t3.medium.search"
  instance_count        = 1
  ebs_volume_size       = 50

  tags = var.tags
}

module "s3" {
  source = "../../modules/s3"

  project_name         = var.project_name
  environment          = var.environment
  cors_allowed_origins = ["http://localhost:3000", "https://dev.deepgenomeresearch.com"]

  tags = var.tags
}

module "qdrant" {
  source = "../../modules/qdrant"

  project_name  = var.project_name
  environment   = var.environment
  namespace     = "deep-genome"
  replica_count = 1
  storage_size  = "20Gi"

  tags = var.tags

  depends_on = [module.eks]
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
