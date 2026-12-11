output "table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio availability."
  value       = aws_dynamodb_table.availability.name
}

output "table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio availability."
  value       = aws_dynamodb_table.availability.arn
}
