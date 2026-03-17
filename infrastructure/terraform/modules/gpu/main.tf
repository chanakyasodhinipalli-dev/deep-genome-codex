data "aws_ssm_parameter" "gpu_ami" {
  name = "/aws/service/eks/optimized-ami/${var.cluster_version}/amazon-linux-2-gpu/recommended/image_id"
}

resource "aws_launch_template" "gpu" {
  name_prefix = "${var.project_name}-${var.environment}-gpu-"

  image_id = data.aws_ssm_parameter.gpu_ami.value

  block_device_mappings {
    device_name = "/dev/xvda"
    ebs {
      volume_size           = 200
      volume_type           = "gp3"
      encrypted             = true
      delete_on_termination = true
    }
  }

  tag_specifications {
    resource_type = "instance"
    tags = {
      Name      = "${var.project_name}-${var.environment}-gpu-node"
      NodeType  = "gpu"
      GpuModel  = "nvidia"
    }
  }

  user_data = base64encode(<<-USERDATA
    #!/bin/bash
    set -o xtrace
    /etc/eks/bootstrap.sh '${var.cluster_name}' \
      --kubelet-extra-args '--node-labels=node-type=gpu,nvidia.com/gpu.present=true --register-with-taints=nvidia.com/gpu=present:NoSchedule'
  USERDATA
  )

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_eks_node_group" "gpu" {
  cluster_name    = var.cluster_name
  node_group_name = "${var.project_name}-${var.environment}-gpu"
  node_role_arn   = var.node_role_arn
  subnet_ids      = var.subnet_ids

  capacity_type  = "SPOT"
  instance_types = var.gpu_instance_types

  scaling_config {
    desired_size = var.gpu_desired_size
    min_size     = var.gpu_min_size
    max_size     = var.gpu_max_size
  }

  launch_template {
    id      = aws_launch_template.gpu.id
    version = aws_launch_template.gpu.latest_version
  }

  labels = {
    "node-type"                  = "gpu"
    "nvidia.com/gpu.present"     = "true"
  }

  taint {
    key    = "nvidia.com/gpu"
    value  = "present"
    effect = "NO_SCHEDULE"
  }

  update_config {
    max_unavailable = 1
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-gpu-node-group"
  }
}

# ── Spot Instance Interruption Handling ──────────────────────────────────
# EventBridge rule to capture spot interruption warnings (2-minute notice)
# and trigger the GPU cost controller's fallback routing.
resource "aws_cloudwatch_event_rule" "spot_interruption" {
  name        = "${var.project_name}-${var.environment}-spot-interruption"
  description = "Capture EC2 Spot Instance Interruption Warnings for GPU nodes"

  event_pattern = jsonencode({
    source      = ["aws.ec2"]
    detail-type = ["EC2 Spot Instance Interruption Warning"]
  })

  tags = {
    Name = "${var.project_name}-${var.environment}-spot-interruption-rule"
  }
}

resource "aws_cloudwatch_event_rule" "spot_rebalance" {
  name        = "${var.project_name}-${var.environment}-spot-rebalance"
  description = "Capture EC2 Instance Rebalance Recommendations for proactive migration"

  event_pattern = jsonencode({
    source      = ["aws.ec2"]
    detail-type = ["EC2 Instance Rebalance Recommendation"]
  })

  tags = {
    Name = "${var.project_name}-${var.environment}-spot-rebalance-rule"
  }
}

# SNS topic for spot interruption notifications
resource "aws_sns_topic" "spot_interruption" {
  name = "${var.project_name}-${var.environment}-spot-interruption"

  tags = {
    Name = "${var.project_name}-${var.environment}-spot-interruption-topic"
  }
}

resource "aws_cloudwatch_event_target" "spot_interruption_sns" {
  rule      = aws_cloudwatch_event_rule.spot_interruption.name
  target_id = "spot-interruption-sns"
  arn       = aws_sns_topic.spot_interruption.arn
}

resource "aws_cloudwatch_event_target" "spot_rebalance_sns" {
  rule      = aws_cloudwatch_event_rule.spot_rebalance.name
  target_id = "spot-rebalance-sns"
  arn       = aws_sns_topic.spot_interruption.arn
}

resource "aws_sns_topic_policy" "spot_interruption" {
  arn = aws_sns_topic.spot_interruption.arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "events.amazonaws.com" }
        Action    = "SNS:Publish"
        Resource  = aws_sns_topic.spot_interruption.arn
      }
    ]
  })
}

# ── GPU Cost Monitoring CloudWatch Alarms ────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "gpu_cost_daily" {
  alarm_name          = "${var.project_name}-${var.environment}-gpu-cost-daily"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "EstimatedCharges"
  namespace           = "AWS/Billing"
  period              = 86400
  statistic           = "Maximum"
  threshold           = 500
  alarm_description   = "GPU compute cost exceeds $500/day threshold"

  dimensions = {
    ServiceName = "Amazon Elastic Compute Cloud - Compute"
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-gpu-cost-alarm"
  }
}

resource "aws_eks_node_group" "gpu_on_demand" {
  cluster_name    = var.cluster_name
  node_group_name = "${var.project_name}-${var.environment}-gpu-ondemand"
  node_role_arn   = var.node_role_arn
  subnet_ids      = var.subnet_ids

  capacity_type  = "ON_DEMAND"
  instance_types = var.gpu_instance_types

  scaling_config {
    desired_size = 0
    min_size     = 0
    max_size     = var.gpu_max_size
  }

  launch_template {
    id      = aws_launch_template.gpu.id
    version = aws_launch_template.gpu.latest_version
  }

  labels = {
    "node-type"                  = "gpu"
    "nvidia.com/gpu.present"     = "true"
    "capacity-type"              = "on-demand"
  }

  taint {
    key    = "nvidia.com/gpu"
    value  = "present"
    effect = "NO_SCHEDULE"
  }

  update_config {
    max_unavailable = 1
  }

  tags = {
    Name = "${var.project_name}-${var.environment}-gpu-ondemand-node-group"
  }
}
