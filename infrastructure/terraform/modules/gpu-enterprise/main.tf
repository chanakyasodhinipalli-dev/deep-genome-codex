# ──────────────────────────────────────────────────────────────────────
# Enterprise GPU Scaling Module
# Provisions 16-32 H100 GPUs via reserved capacity on AWS EKS with
# p5.48xlarge instances (8 H100s each), EFA networking for NCCL
# multi-node training, and spot burst overflow for peak demand.
# ──────────────────────────────────────────────────────────────────────

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
    helm = {
      source  = "hashicorp/helm"
      version = ">= 2.12"
    }
  }
}

data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
  filter {
    name   = "opt-in-status"
    values = ["opt-in-not-required"]
  }
}

data "aws_ssm_parameter" "gpu_ami" {
  name = "/aws/service/eks/optimized-ami/${var.cluster_version}/amazon-linux-2-gpu/recommended/image_id"
}

locals {
  name_prefix         = "${var.project_name}-${var.environment}"
  nodes_per_reservation = var.reserved_gpu_count / 8
  primary_az          = data.aws_availability_zones.available.names[0]
  secondary_az        = data.aws_availability_zones.available.names[1]
  reservation_end     = timeadd(timestamp(), "${var.reservation_duration_days * 24}h")

  common_tags = {
    Project     = "deep-genome-codex"
    Environment = var.environment
    Component   = "gpu-enterprise"
    ManagedBy   = "terraform"
  }
}

# ── EC2 Capacity Reservations (H100 Reserved Instances) ──────────────

resource "aws_ec2_capacity_reservation" "primary" {
  instance_type           = "p5.48xlarge"
  instance_platform       = "Linux/UNIX"
  availability_zone       = local.primary_az
  instance_count          = ceil(local.nodes_per_reservation / 2)
  instance_match_criteria = "targeted"
  end_date_type           = "limited"
  end_date                = local.reservation_end
  tenancy                 = "default"

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-gpu-enterprise-reservation-primary"
    Role = "primary"
    AZ   = local.primary_az
  })

  lifecycle {
    ignore_changes = [end_date]
  }
}

resource "aws_ec2_capacity_reservation" "secondary" {
  instance_type           = "p5.48xlarge"
  instance_platform       = "Linux/UNIX"
  availability_zone       = local.secondary_az
  instance_count          = floor(local.nodes_per_reservation / 2)
  instance_match_criteria = "targeted"
  end_date_type           = "limited"
  end_date                = local.reservation_end
  tenancy                 = "default"

  tags = merge(local.common_tags, {
    Name = "${local.name_prefix}-gpu-enterprise-reservation-secondary"
    Role = "secondary"
    AZ   = local.secondary_az
  })

  lifecycle {
    ignore_changes = [end_date]
  }
}

# ── Launch Template for Enterprise GPU Nodes ─────────────────────────

resource "aws_launch_template" "gpu_enterprise" {
  name_prefix = "${local.name_prefix}-gpu-enterprise-"

  image_id = data.aws_ssm_parameter.gpu_ami.value

  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      volume_size           = 500
      volume_type           = "gp3"
      iops                  = 16000
      throughput            = 1000
      encrypted             = true
      delete_on_termination = true
    }
  }

  # EFA network interfaces for NCCL multi-node training
  network_interfaces {
    device_index                = 0
    associate_public_ip_address = false
    delete_on_termination       = true
    interface_type              = "efa"
    security_groups             = var.security_group_ids
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  monitoring {
    enabled = true
  }

  tag_specifications {
    resource_type = "instance"
    tags = merge(local.common_tags, {
      Name     = "${local.name_prefix}-gpu-enterprise-node"
      NodeType = "gpu-enterprise"
      GpuModel = "h100"
    })
  }

  tag_specifications {
    resource_type = "volume"
    tags = merge(local.common_tags, {
      Name = "${local.name_prefix}-gpu-enterprise-volume"
    })
  }

  user_data = base64encode(<<-USERDATA
    #!/bin/bash
    set -o xtrace

    # Configure NVIDIA fabric manager for NVSwitch topology
    systemctl enable nvidia-fabricmanager
    systemctl start nvidia-fabricmanager

    # Enable persistent mode for GPUs
    nvidia-smi -pm 1

    # Set GPU clocks to maximum for consistent performance
    nvidia-smi --auto-boost-default=0

    # Configure EFA for NCCL
    export FI_EFA_USE_DEVICE_RDMA=1
    export NCCL_ALGO=Ring,Tree
    export NCCL_PROTO=Simple
    export FI_PROVIDER=efa
    export NCCL_NET_GDR_LEVEL=PHB

    # EKS bootstrap with enterprise GPU labels and taints
    /etc/eks/bootstrap.sh '${var.cluster_name}' \
      --kubelet-extra-args '--node-labels=node-type=gpu-enterprise,gpu.model=h100,capacity=reserved,nvidia.com/gpu.present=true --register-with-taints=nvidia.com/gpu-enterprise=present:NoSchedule' \
      --container-runtime containerd
  USERDATA
  )

  lifecycle {
    create_before_destroy = true
  }
}

# ── EKS Node Group: Reserved Capacity ────────────────────────────────

resource "aws_eks_node_group" "gpu_enterprise_reserved" {
  cluster_name    = var.cluster_name
  node_group_name = "${local.name_prefix}-gpu-enterprise-reserved"
  node_role_arn   = var.node_role_arn
  subnet_ids      = var.subnet_ids

  capacity_type  = "ON_DEMAND"
  instance_types = var.gpu_instance_types

  scaling_config {
    desired_size = var.min_gpu_nodes
    min_size     = var.min_gpu_nodes
    max_size     = var.max_gpu_nodes
  }

  launch_template {
    id      = aws_launch_template.gpu_enterprise.id
    version = aws_launch_template.gpu_enterprise.latest_version
  }

  labels = {
    "node-type"              = "gpu-enterprise"
    "gpu.model"              = "h100"
    "capacity"               = "reserved"
    "nvidia.com/gpu.present" = "true"
  }

  taint {
    key    = "nvidia.com/gpu-enterprise"
    value  = "present"
    effect = "NO_SCHEDULE"
  }

  update_config {
    max_unavailable = 1
  }

  tags = merge(local.common_tags, {
    Name             = "${local.name_prefix}-gpu-enterprise-reserved"
    CapacityType     = "reserved"
    ReservationAZPri = local.primary_az
    ReservationAZSec = local.secondary_az
  })

  depends_on = [
    aws_ec2_capacity_reservation.primary,
    aws_ec2_capacity_reservation.secondary,
  ]
}

# ── EKS Node Group: Spot Burst Overflow ──────────────────────────────

resource "aws_launch_template" "gpu_enterprise_burst" {
  name_prefix = "${local.name_prefix}-gpu-enterprise-burst-"

  image_id = data.aws_ssm_parameter.gpu_ami.value

  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      volume_size           = 500
      volume_type           = "gp3"
      iops                  = 16000
      throughput            = 1000
      encrypted             = true
      delete_on_termination = true
    }
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    http_put_response_hop_limit = 2
  }

  monitoring {
    enabled = true
  }

  tag_specifications {
    resource_type = "instance"
    tags = merge(local.common_tags, {
      Name     = "${local.name_prefix}-gpu-enterprise-burst-node"
      NodeType = "gpu-enterprise-burst"
      GpuModel = "h100-or-a100"
    })
  }

  user_data = base64encode(<<-USERDATA
    #!/bin/bash
    set -o xtrace

    # Enable persistent mode for GPUs
    nvidia-smi -pm 1

    # Configure EFA for NCCL if available
    if [ -d /opt/amazon/efa ]; then
      export FI_EFA_USE_DEVICE_RDMA=1
      export NCCL_ALGO=Ring,Tree
      export NCCL_PROTO=Simple
      export FI_PROVIDER=efa
    fi

    # EKS bootstrap with burst GPU labels and taints
    /etc/eks/bootstrap.sh '${var.cluster_name}' \
      --kubelet-extra-args '--node-labels=node-type=gpu-enterprise,gpu.model=h100,capacity=burst,nvidia.com/gpu.present=true --register-with-taints=nvidia.com/gpu-enterprise=present:NoSchedule' \
      --container-runtime containerd
  USERDATA
  )

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_eks_node_group" "gpu_enterprise_burst" {
  cluster_name    = var.cluster_name
  node_group_name = "${local.name_prefix}-gpu-enterprise-burst"
  node_role_arn   = var.node_role_arn
  subnet_ids      = var.subnet_ids

  capacity_type  = "SPOT"
  instance_types = ["p5.48xlarge", "p4d.24xlarge"]

  scaling_config {
    desired_size = 0
    min_size     = 0
    max_size     = var.burst_max_nodes
  }

  launch_template {
    id      = aws_launch_template.gpu_enterprise_burst.id
    version = aws_launch_template.gpu_enterprise_burst.latest_version
  }

  labels = {
    "node-type"              = "gpu-enterprise"
    "capacity"               = "burst"
    "nvidia.com/gpu.present" = "true"
  }

  taint {
    key    = "nvidia.com/gpu-enterprise"
    value  = "present"
    effect = "NO_SCHEDULE"
  }

  update_config {
    max_unavailable = 1
  }

  tags = merge(local.common_tags, {
    Name         = "${local.name_prefix}-gpu-enterprise-burst"
    CapacityType = "spot-burst"
  })
}

# ── NVIDIA GPU Operator (Helm) ───────────────────────────────────────

resource "helm_release" "nvidia_gpu_operator" {
  name             = "nvidia-gpu-operator"
  repository       = "https://helm.ngc.nvidia.com/nvidia"
  chart            = "gpu-operator"
  version          = "v24.9.0"
  namespace        = "gpu-operator"
  create_namespace = true
  timeout          = 900
  wait             = true

  set {
    name  = "operator.defaultRuntime"
    value = "containerd"
  }

  set {
    name  = "driver.enabled"
    value = "true"
  }

  set {
    name  = "driver.version"
    value = "550.127.05"
  }

  set {
    name  = "toolkit.enabled"
    value = "true"
  }

  set {
    name  = "devicePlugin.enabled"
    value = "true"
  }

  set {
    name  = "mig.strategy"
    value = "mixed"
  }

  set {
    name  = "gfd.enabled"
    value = "true"
  }

  set {
    name  = "nfd.enabled"
    value = "true"
  }

  set {
    name  = "dcgmExporter.enabled"
    value = "true"
  }

  set {
    name  = "dcgmExporter.serviceMonitor.enabled"
    value = "true"
  }

  set {
    name  = "dcgmExporter.serviceMonitor.interval"
    value = "15s"
  }

  depends_on = [
    aws_eks_node_group.gpu_enterprise_reserved,
  ]
}

# ── NVIDIA DCGM Exporter for GPU Metrics ────────────────────────────

resource "helm_release" "dcgm_exporter" {
  name             = "dcgm-exporter"
  repository       = "https://nvidia.github.io/dcgm-exporter/helm-charts"
  chart            = "dcgm-exporter"
  version          = "3.6.0"
  namespace        = "gpu-operator"
  create_namespace = false
  timeout          = 300
  wait             = true

  set {
    name  = "serviceMonitor.enabled"
    value = "true"
  }

  set {
    name  = "serviceMonitor.interval"
    value = "15s"
  }

  set {
    name  = "serviceMonitor.additionalLabels.release"
    value = "prometheus"
  }

  set {
    name  = "tolerations[0].key"
    value = "nvidia.com/gpu-enterprise"
  }

  set {
    name  = "tolerations[0].operator"
    value = "Exists"
  }

  set {
    name  = "tolerations[0].effect"
    value = "NoSchedule"
  }

  set {
    name  = "tolerations[1].key"
    value = "nvidia.com/gpu"
  }

  set {
    name  = "tolerations[1].operator"
    value = "Exists"
  }

  set {
    name  = "tolerations[1].effect"
    value = "NoSchedule"
  }

  set {
    name  = "arguments[0]"
    value = "-f"
  }

  set {
    name  = "arguments[1]"
    value = "/etc/dcgm-exporter/dcp-metrics-included.csv"
  }

  depends_on = [
    helm_release.nvidia_gpu_operator,
  ]
}
