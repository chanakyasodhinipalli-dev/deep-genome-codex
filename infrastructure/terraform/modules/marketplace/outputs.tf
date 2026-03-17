output "metering_role_arn" {
  description = "ARN of the IAM role for Marketplace metering API calls"
  value       = aws_iam_role.marketplace_metering.arn
}

output "entitlement_queue_url" {
  description = "URL of the SQS queue that receives Marketplace entitlement change messages"
  value       = aws_sqs_queue.entitlement_queue.url
}

output "entitlement_queue_arn" {
  description = "ARN of the SQS entitlement queue"
  value       = aws_sqs_queue.entitlement_queue.arn
}

output "entitlement_dlq_url" {
  description = "URL of the dead-letter queue for failed entitlement messages"
  value       = aws_sqs_queue.entitlement_dlq.url
}

output "subscription_topic_arn" {
  description = "ARN of the SNS topic for marketplace subscription lifecycle notifications"
  value       = aws_sns_topic.subscription_notifications.arn
}

output "entitlement_lambda_arn" {
  description = "ARN of the Lambda function that processes entitlement changes"
  value       = aws_lambda_function.entitlement_processor.arn
}

output "log_group_name" {
  description = "CloudWatch log group name for marketplace events"
  value       = aws_cloudwatch_log_group.marketplace_events.name
}
