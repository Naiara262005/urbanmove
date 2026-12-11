output "table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio maintenance."
  value       = aws_dynamodb_table.maintenance.name
}

output "table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio maintenance."
  value       = aws_dynamodb_table.maintenance.arn
}
