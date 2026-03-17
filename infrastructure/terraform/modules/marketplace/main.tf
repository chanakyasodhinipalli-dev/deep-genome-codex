# ──────────────────────────────────────────────────────────────────────
# AWS Marketplace Integration Module
# Registers the Deep Genome Research SaaS product on AWS Marketplace,
# configures metering, entitlement processing, and subscription events.
# ──────────────────────────────────────────────────────────────────────

terraform {
  required_version = ">= 1.5"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = ">= 5.0"
    }
  }
}

data "aws_caller_identity" "current" {}
data "aws_region" "current" {}

locals {
  name_prefix = "dgr-${var.environment}-marketplace"
  account_id  = data.aws_caller_identity.current.account_id
  region      = data.aws_region.current.name

  common_tags = {
    Project     = "deep-genome-codex"
    Environment = var.environment
    Component   = "marketplace"
    ManagedBy   = "terraform"
  }
}

# ── IAM Role for Marketplace Metering ────────────────────────────────

data "aws_iam_policy_document" "metering_assume_role" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "marketplace_metering" {
  name               = "${local.name_prefix}-metering-role"
  assume_role_policy = data.aws_iam_policy_document.metering_assume_role.json
  tags               = local.common_tags
}

data "aws_iam_policy_document" "marketplace_metering" {
  statement {
    sid    = "MarketplaceMetering"
    effect = "Allow"
    actions = [
      "aws-marketplace:ResolveCustomer",
      "aws-marketplace:BatchMeterUsage",
      "aws-marketplace:MeterUsage",
      "aws-marketplace:RegisterUsage",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "MarketplaceEntitlements"
    effect = "Allow"
    actions = [
      "aws-marketplace:GetEntitlements",
    ]
    resources = ["*"]
  }

  statement {
    sid    = "SQSAccess"
    effect = "Allow"
    actions = [
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
      "sqs:ChangeMessageVisibility",
    ]
    resources = [aws_sqs_queue.entitlement_queue.arn]
  }

  statement {
    sid    = "SNSPublish"
    effect = "Allow"
    actions = [
      "sns:Publish",
    ]
    resources = [aws_sns_topic.subscription_notifications.arn]
  }

  statement {
    sid    = "CloudWatchLogs"
    effect = "Allow"
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = [
      "${aws_cloudwatch_log_group.marketplace_events.arn}:*",
    ]
  }
}

resource "aws_iam_role_policy" "marketplace_metering" {
  name   = "${local.name_prefix}-metering-policy"
  role   = aws_iam_role.marketplace_metering.id
  policy = data.aws_iam_policy_document.marketplace_metering.json
}

# ── SQS Queue for Entitlement Messages ──────────────────────────────

resource "aws_sqs_queue" "entitlement_dlq" {
  name                      = "${local.name_prefix}-entitlement-dlq"
  message_retention_seconds = 1209600 # 14 days
  tags                      = local.common_tags
}

resource "aws_sqs_queue" "entitlement_queue" {
  name                       = "${local.name_prefix}-entitlement-queue"
  visibility_timeout_seconds = 300
  message_retention_seconds  = 345600 # 4 days
  receive_wait_time_seconds  = 20

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.entitlement_dlq.arn
    maxReceiveCount     = 5
  })

  tags = local.common_tags
}

resource "aws_sqs_queue_policy" "entitlement_queue" {
  queue_url = aws_sqs_queue.entitlement_queue.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowSNSMessages"
        Effect    = "Allow"
        Principal = { Service = "sns.amazonaws.com" }
        Action    = "sqs:SendMessage"
        Resource  = aws_sqs_queue.entitlement_queue.arn
        Condition = {
          ArnEquals = {
            "aws:SourceArn" = aws_sns_topic.subscription_notifications.arn
          }
        }
      },
      {
        Sid       = "AllowMarketplaceMessages"
        Effect    = "Allow"
        Principal = { Service = "marketplace.amazonaws.com" }
        Action    = "sqs:SendMessage"
        Resource  = aws_sqs_queue.entitlement_queue.arn
      }
    ]
  })
}

# ── SNS Topic for Subscription Notifications ─────────────────────────

resource "aws_sns_topic" "subscription_notifications" {
  name = "${local.name_prefix}-subscription-notifications"
  tags = local.common_tags
}

resource "aws_sns_topic_policy" "subscription_notifications" {
  arn = aws_sns_topic.subscription_notifications.arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowMarketplacePublish"
        Effect    = "Allow"
        Principal = { Service = "marketplace.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.subscription_notifications.arn
      }
    ]
  })
}

resource "aws_sns_topic_subscription" "entitlement_sqs" {
  topic_arn = aws_sns_topic.subscription_notifications.arn
  protocol  = "sqs"
  endpoint  = aws_sqs_queue.entitlement_queue.arn
}

resource "aws_sns_topic_subscription" "notification_email" {
  count     = var.notification_email != "" ? 1 : 0
  topic_arn = aws_sns_topic.subscription_notifications.arn
  protocol  = "email"
  endpoint  = var.notification_email
}

# ── CloudWatch Log Group ─────────────────────────────────────────────

resource "aws_cloudwatch_log_group" "marketplace_events" {
  name              = "/dgr/${var.environment}/marketplace"
  retention_in_days = 90
  tags              = local.common_tags
}

# ── Lambda: Entitlement Change Processor ─────────────────────────────

resource "aws_iam_role" "entitlement_lambda" {
  name = "${local.name_prefix}-entitlement-lambda-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "lambda.amazonaws.com" }
        Action    = "sts:AssumeRole"
      }
    ]
  })

  tags = local.common_tags
}

resource "aws_iam_role_policy" "entitlement_lambda" {
  name = "${local.name_prefix}-entitlement-lambda-policy"
  role = aws_iam_role.entitlement_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "SQSRead"
        Effect = "Allow"
        Action = [
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:GetQueueAttributes",
        ]
        Resource = aws_sqs_queue.entitlement_queue.arn
      },
      {
        Sid    = "MarketplaceEntitlements"
        Effect = "Allow"
        Action = [
          "aws-marketplace:GetEntitlements",
          "aws-marketplace:ResolveCustomer",
        ]
        Resource = "*"
      },
      {
        Sid    = "CloudWatchLogs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "arn:aws:logs:${local.region}:${local.account_id}:log-group:/aws/lambda/${local.name_prefix}-entitlement-processor:*"
      },
      {
        Sid    = "SNSPublish"
        Effect = "Allow"
        Action = ["sns:Publish"]
        Resource = aws_sns_topic.subscription_notifications.arn
      }
    ]
  })
}

resource "aws_lambda_function" "entitlement_processor" {
  function_name = "${local.name_prefix}-entitlement-processor"
  role          = aws_iam_role.entitlement_lambda.arn
  handler       = "index.handler"
  runtime       = "python3.12"
  timeout       = 60
  memory_size   = 256

  filename         = data.archive_file.entitlement_lambda.output_path
  source_code_hash = data.archive_file.entitlement_lambda.output_base64sha256

  environment {
    variables = {
      PRODUCT_ID             = var.product_id
      ENVIRONMENT            = var.environment
      SNS_TOPIC_ARN          = aws_sns_topic.subscription_notifications.arn
      LOG_GROUP              = aws_cloudwatch_log_group.marketplace_events.name
      ENTITLEMENT_QUEUE_URL  = aws_sqs_queue.entitlement_queue.url
    }
  }

  tags = local.common_tags
}

data "archive_file" "entitlement_lambda" {
  type        = "zip"
  output_path = "${path.module}/lambda/entitlement_processor.zip"

  source {
    content  = <<-PYTHON
import json
import logging
import os
from datetime import datetime, timezone

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

marketplace_client = boto3.client("marketplace-entitlement")
sns_client = boto3.client("sns")
logs_client = boto3.client("logs")

PRODUCT_ID = os.environ["PRODUCT_ID"]
SNS_TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]
ENVIRONMENT = os.environ["ENVIRONMENT"]

PLAN_MAPPING = {
    "DGRStarter": "starter",
    "DGRProfessional": "professional",
    "DGREnterprise": "enterprise",
    "DGRAcademic": "academic",
}


def handler(event, context):
    """Process AWS Marketplace entitlement change messages from SQS."""
    logger.info("Processing %d records", len(event.get("Records", [])))

    for record in event.get("Records", []):
        try:
            body = json.loads(record["body"])
            message = json.loads(body.get("Message", body))
            action = message.get("action", "unknown")
            customer_id = message.get("customer-identifier", "")
            product_code = message.get("product-code", "")

            logger.info(
                "Entitlement event: action=%s customer=%s product=%s",
                action,
                customer_id,
                product_code,
            )

            if action == "subscribe-success":
                handle_subscribe(customer_id, product_code, message)
            elif action == "subscribe-fail":
                handle_subscribe_failure(customer_id, product_code, message)
            elif action == "unsubscribe-pending":
                handle_unsubscribe_pending(customer_id, product_code, message)
            elif action == "unsubscribe-success":
                handle_unsubscribe(customer_id, product_code, message)
            elif action == "entitlement-updated":
                handle_entitlement_update(customer_id, product_code, message)
            else:
                logger.warning("Unknown action: %s", action)

        except Exception:
            logger.exception("Failed to process record: %s", record.get("messageId"))
            raise

    return {"statusCode": 200, "body": json.dumps({"processed": len(event.get("Records", []))})}


def handle_subscribe(customer_id, product_code, message):
    """Process a successful subscription."""
    entitlements = get_entitlements(customer_id, product_code)
    plan = resolve_plan(entitlements)

    notify(
        "marketplace.subscription.created",
        {
            "customer_id": customer_id,
            "product_code": product_code,
            "plan": plan,
            "entitlements": entitlements,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    logger.info("Subscription created: customer=%s plan=%s", customer_id, plan)


def handle_subscribe_failure(customer_id, product_code, message):
    """Process a failed subscription attempt."""
    notify(
        "marketplace.subscription.failed",
        {
            "customer_id": customer_id,
            "product_code": product_code,
            "reason": message.get("failure-reason", "unknown"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    logger.warning("Subscription failed: customer=%s", customer_id)


def handle_unsubscribe_pending(customer_id, product_code, message):
    """Process a pending unsubscription (grace period)."""
    notify(
        "marketplace.subscription.cancellation_pending",
        {
            "customer_id": customer_id,
            "product_code": product_code,
            "effective_date": message.get("effective-date", ""),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    logger.info("Unsubscribe pending: customer=%s", customer_id)


def handle_unsubscribe(customer_id, product_code, message):
    """Process a completed unsubscription."""
    notify(
        "marketplace.subscription.cancelled",
        {
            "customer_id": customer_id,
            "product_code": product_code,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    logger.info("Unsubscribed: customer=%s", customer_id)


def handle_entitlement_update(customer_id, product_code, message):
    """Process an entitlement change (plan upgrade/downgrade)."""
    entitlements = get_entitlements(customer_id, product_code)
    plan = resolve_plan(entitlements)

    notify(
        "marketplace.entitlement.updated",
        {
            "customer_id": customer_id,
            "product_code": product_code,
            "plan": plan,
            "entitlements": entitlements,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )
    logger.info("Entitlement updated: customer=%s plan=%s", customer_id, plan)


def get_entitlements(customer_id, product_code):
    """Retrieve current entitlements for a customer."""
    try:
        response = marketplace_client.get_entitlements(
            ProductCode=product_code,
            Filter={"CUSTOMER_IDENTIFIER": [customer_id]},
        )
        return [
            {
                "dimension": e["Dimension"],
                "value": e.get("Value", {}).get("IntegerValue", 0),
                "expiration": e.get("ExpirationDate", "").isoformat()
                if e.get("ExpirationDate")
                else None,
            }
            for e in response.get("Entitlements", [])
        ]
    except Exception:
        logger.exception("Failed to get entitlements for %s", customer_id)
        return []


def resolve_plan(entitlements):
    """Map marketplace entitlement dimensions to internal plan names."""
    for ent in entitlements:
        dimension = ent.get("dimension", "")
        if dimension in PLAN_MAPPING:
            return PLAN_MAPPING[dimension]
    return "starter"


def notify(event_type, payload):
    """Publish a notification to SNS for downstream processing."""
    sns_client.publish(
        TopicArn=SNS_TOPIC_ARN,
        Subject=event_type,
        Message=json.dumps(
            {
                "event_type": event_type,
                "environment": ENVIRONMENT,
                "payload": payload,
            }
        ),
        MessageAttributes={
            "event_type": {"DataType": "String", "StringValue": event_type},
            "environment": {"DataType": "String", "StringValue": ENVIRONMENT},
        },
    )
    PYTHON
    filename = "index.py"
  }
}

resource "aws_lambda_event_source_mapping" "entitlement_sqs" {
  event_source_arn                   = aws_sqs_queue.entitlement_queue.arn
  function_name                      = aws_lambda_function.entitlement_processor.arn
  batch_size                         = 10
  maximum_batching_window_in_seconds = 30
  enabled                            = true

  scaling_config {
    maximum_concurrency = 5
  }
}

resource "aws_lambda_permission" "allow_sqs" {
  statement_id  = "AllowSQSInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.entitlement_processor.function_name
  principal     = "sqs.amazonaws.com"
  source_arn    = aws_sqs_queue.entitlement_queue.arn
}

# ── CloudWatch Alarms ────────────────────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "entitlement_dlq_messages" {
  alarm_name          = "${local.name_prefix}-entitlement-dlq-not-empty"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 300
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "Entitlement DLQ has unprocessed messages"
  alarm_actions       = [aws_sns_topic.subscription_notifications.arn]

  dimensions = {
    QueueName = aws_sqs_queue.entitlement_dlq.name
  }

  tags = local.common_tags
}

resource "aws_cloudwatch_metric_alarm" "lambda_errors" {
  alarm_name          = "${local.name_prefix}-entitlement-lambda-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "Errors"
  namespace           = "AWS/Lambda"
  period              = 300
  statistic           = "Sum"
  threshold           = 3
  alarm_description   = "Entitlement processor Lambda has errors"
  alarm_actions       = [aws_sns_topic.subscription_notifications.arn]

  dimensions = {
    FunctionName = aws_lambda_function.entitlement_processor.function_name
  }

  tags = local.common_tags
}
