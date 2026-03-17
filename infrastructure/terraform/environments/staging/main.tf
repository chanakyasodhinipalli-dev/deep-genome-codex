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
    key            = "staging/terraform.tfstate"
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
  node_instance_types = ["t3.xlarge"]
  node_desired_size   = 3
  node_min_size       = 2
  node_max_size       = 8

  tags = var.tags
}

module "rds" {
  source = "../../modules/rds"

  project_name          = var.project_name
  environment           = var.environment
  vpc_id                = module.eks.vpc_id
  subnet_ids            = module.eks.private_subnet_ids
  eks_security_group_id = module.eks.cluster_security_group_id
  instance_class        = "db.r6g.large"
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
  node_type             = "cache.r6g.large"
  num_cache_clusters    = 2

  tags = var.tags
}

module "elasticsearch" {
  source = "../../modules/elasticsearch"

  project_name          = var.project_name
  environment           = var.environment
  vpc_id                = module.eks.vpc_id
  subnet_ids            = module.eks.private_subnet_ids
  eks_security_group_id = module.eks.cluster_security_group_id
  instance_type         = "m6g.large.search"
  instance_count        = 2
  ebs_volume_size       = 100

  tags = var.tags
}

module "s3" {
  source = "../../modules/s3"

  project_name         = var.project_name
  environment          = var.environment
  cors_allowed_origins = ["https://staging.deepgenomeresearch.com"]

  tags = var.tags
}

module "qdrant" {
  source = "../../modules/qdrant"

  project_name  = var.project_name
  environment   = var.environment
  namespace     = "deep-genome"
  replica_count = 2
  storage_size  = "50Gi"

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
  gpu_instance_types = ["g5.xlarge"]
  gpu_desired_size   = 0
  gpu_min_size       = 0
  gpu_max_size       = 2

  tags = var.tags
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
