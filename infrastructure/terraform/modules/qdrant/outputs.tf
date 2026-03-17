output "http_endpoint" {
  description = "Qdrant HTTP API endpoint"
  value       = "qdrant.${var.namespace}.svc.cluster.local:6333"
}

output "grpc_endpoint" {
  description = "Qdrant gRPC endpoint"
  value       = "qdrant.${var.namespace}.svc.cluster.local:6334"
}

output "release_name" {
  description = "Helm release name"
  value       = helm_release.qdrant.name
}
