output "gpu_spot_node_group_arn" {
  description = "ARN of the GPU spot node group"
  value       = aws_eks_node_group.gpu.arn
}

output "gpu_on_demand_node_group_arn" {
  description = "ARN of the GPU on-demand fallback node group"
  value       = aws_eks_node_group.gpu_on_demand.arn
}

output "launch_template_id" {
  description = "ID of the GPU launch template"
  value       = aws_launch_template.gpu.id
}

output "spot_interruption_sns_topic_arn" {
  description = "ARN of the SNS topic for spot instance interruption notifications"
  value       = aws_sns_topic.spot_interruption.arn
}

output "spot_interruption_event_rule_arn" {
  description = "ARN of the EventBridge rule for spot interruption warnings"
  value       = aws_cloudwatch_event_rule.spot_interruption.arn
}

output "gpu_cost_alarm_arn" {
  description = "ARN of the GPU daily cost CloudWatch alarm"
  value       = aws_cloudwatch_metric_alarm.gpu_cost_daily.arn
}
