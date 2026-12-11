resource "aws_dynamodb_table" "maintenance" {
  name         = "urbanmove-maintenance-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "order_id"

  attribute {
    name = "order_id"
    type = "S"
  }

  attribute {
    name = "vehicle_id"
    type = "S"
  }

  attribute {
    name = "status"
    type = "S"
  }

  global_secondary_index {
    name            = "vehicle-status-index"
    hash_key        = "vehicle_id"
    range_key       = "status"
    projection_type = "ALL"
  }

  tags = {
    Project     = "urbanmove"
    Environment = var.environment
    Service     = "maintenance"
  }
}
