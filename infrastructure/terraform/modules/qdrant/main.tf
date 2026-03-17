resource "helm_release" "qdrant" {
  name       = "qdrant"
  repository = "https://qdrant.github.io/qdrant-helm"
  chart      = "qdrant"
  version    = "0.10.1"
  namespace  = var.namespace

  set {
    name  = "replicaCount"
    value = var.replica_count
  }

  set {
    name  = "resources.requests.memory"
    value = "2Gi"
  }

  set {
    name  = "resources.requests.cpu"
    value = "1"
  }

  set {
    name  = "resources.limits.memory"
    value = "4Gi"
  }

  set {
    name  = "resources.limits.cpu"
    value = "2"
  }

  set {
    name  = "persistence.size"
    value = var.storage_size
  }

  set {
    name  = "persistence.storageClassName"
    value = "gp3"
  }

  set {
    name  = "service.type"
    value = "ClusterIP"
  }

  set {
    name  = "service.ports.http"
    value = "6333"
  }

  set {
    name  = "service.ports.grpc"
    value = "6334"
  }

  set {
    name  = "config.storage.performance.optimizer_cpu_budget"
    value = "1"
  }

  set {
    name  = "config.storage.wal.wal_capacity_mb"
    value = "256"
  }

  values = [
    yamlencode({
      tolerations = []
      affinity = {
        nodeAffinity = {
          requiredDuringSchedulingIgnoredDuringExecution = {
            nodeSelectorTerms = [
              {
                matchExpressions = [
                  {
                    key      = "node-type"
                    operator = "In"
                    values   = ["general"]
                  }
                ]
              }
            ]
          }
        }
      }
    })
  ]
}
