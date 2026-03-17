output "reserved_node_group_name" {
  description = "Name of the reserved GPU enterprise EKS node group"
  value       = aws_eks_node_group.gpu_enterprise_reserved.node_group_name
}

output "burst_node_group_name" {
  description = "Name of the spot burst GPU enterprise EKS node group"
  value       = aws_eks_node_group.gpu_enterprise_burst.node_group_name
}

output "capacity_reservation_ids" {
  description = "IDs of the EC2 capacity reservations for H100 instances"
  value = [
    aws_ec2_capacity_reservation.primary.id,
    aws_ec2_capacity_reservation.secondary.id,
  ]
}

output "total_gpu_count" {
  description = "Total number of H100 GPUs provisioned across all reservations"
  value       = (aws_ec2_capacity_reservation.primary.instance_count + aws_ec2_capacity_reservation.secondary.instance_count) * 8
}

output "reserved_node_group_arn" {
  description = "ARN of the reserved GPU enterprise EKS node group"
  value       = aws_eks_node_group.gpu_enterprise_reserved.arn
}

output "burst_node_group_arn" {
  description = "ARN of the spot burst GPU enterprise EKS node group"
  value       = aws_eks_node_group.gpu_enterprise_burst.arn
}

output "launch_template_id" {
  description = "ID of the enterprise GPU launch template"
  value       = aws_launch_template.gpu_enterprise.id
}

output "gpu_operator_namespace" {
  description = "Kubernetes namespace where the NVIDIA GPU Operator is installed"
  value       = helm_release.nvidia_gpu_operator.namespace
}
