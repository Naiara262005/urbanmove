output "table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio relocation."
  value       = aws_dynamodb_table.relocation.name
}

output "table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio relocation."
  value       = aws_dynamodb_table.relocation.arn
}
