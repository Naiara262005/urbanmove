locals {
  use_external_role = trimspace(var.role_arn) != ""
  resolved_role_arn = local.use_external_role ? var.role_arn : aws_iam_role.lambda_exec[0].arn
}

data "aws_iam_policy_document" "lambda_assume_role" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "lambda_exec" {
  count = local.use_external_role ? 0 : 1

  name               = "urbanmove-maintenance-detector-role-${var.environment}"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume_role.json

  tags = {
    Project     = "urbanmove"
    Environment = var.environment
    Service     = "lambda-maintenance-detector"
  }
}

data "aws_iam_policy_document" "lambda_permissions" {
  statement {
    sid = "AllowSQSConsume"
    actions = [
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",
      "sqs:GetQueueAttributes",
    ]
    resources = [var.source_queue_arn]
  }

  statement {
    sid = "AllowProcessedEventsDynamoDB"
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
    ]
    resources = ["arn:aws:dynamodb:*:*:table/${var.processed_events_table_name}"]
  }

  statement {
    sid = "AllowCloudWatchLogs"
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["arn:aws:logs:*:*:*"]
  }
}

resource "aws_iam_role_policy" "lambda_exec" {
  count = local.use_external_role ? 0 : 1

  name   = "urbanmove-maintenance-detector-policy-${var.environment}"
  role   = aws_iam_role.lambda_exec[0].id
  policy = data.aws_iam_policy_document.lambda_permissions.json
}

resource "aws_lambda_function" "maintenance_detector" {
  function_name    = "urbanmove-maintenance-detector-${var.environment}"
  role             = local.resolved_role_arn
  runtime          = "python3.12"
  handler          = "lambdas.maintenance_detector.handler.lambda_handler"
  filename         = var.package_zip_path
  source_code_hash = fileexists(var.package_zip_path) ? filebase64sha256(var.package_zip_path) : null
  timeout          = 30
  memory_size      = 256

  environment {
    variables = {
      URBANMOVE_ENVIRONMENT          = var.environment
      URBANMOVE_SERVICE_NAME         = "lambda-maintenance-detector"
      MAINTENANCE_SERVICE_URL        = var.maintenance_service_url
      PROCESSED_EVENTS_TABLE_NAME    = var.processed_events_table_name
      LOW_BATTERY_THRESHOLD          = tostring(var.low_battery_threshold)
      MAINTENANCE_MAX_USES_THRESHOLD = tostring(var.max_uses_threshold)
      AWS_ENDPOINT_URL               = var.aws_endpoint_url
    }
  }

  tags = {
    Project     = "urbanmove"
    Environment = var.environment
    Service     = "lambda-maintenance-detector"
  }
}

resource "aws_lambda_event_source_mapping" "sqs_trigger" {
  event_source_arn        = var.source_queue_arn
  function_name           = aws_lambda_function.maintenance_detector.arn
  batch_size              = var.batch_size
  function_response_types = ["ReportBatchItemFailures"]
}
