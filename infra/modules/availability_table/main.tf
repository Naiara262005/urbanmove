resource "aws_dynamodb_table" "availability" {
  name         = "urbanmove-availability-${var.environment}"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "vehicle_id"

  attribute {
    name = "vehicle_id"
    type = "S"
  }

  attribute {
    name = "zone_id"
    type = "S"
  }

  attribute {
    name = "status"
    type = "S"
  }

  global_secondary_index {
    name            = "zone-status-index"
    hash_key        = "zone_id"
    range_key       = "status"
    projection_type = "ALL"
  }

  tags = {
    Project     = "urbanmove"
    Environment = var.environment
    Service     = "availability"
  }
}
