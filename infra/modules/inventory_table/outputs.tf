output "table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio inventory."
  value       = aws_dynamodb_table.inventory.name
}

output "table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio inventory."
  value       = aws_dynamodb_table.inventory.arn
}
