environment         = "production"
aws_region          = "us-east-1"
project_name        = "deep-genome-research"
vpc_cidr            = "10.2.0.0/16"
eks_cluster_version = "1.31"
db_name             = "deep_genome"
db_username         = "dgr_admin"

tags = {
  Project     = "deep-genome-research"
  Environment = "production"
  ManagedBy   = "terraform"
  Application = "deep-genome-codex"
}
