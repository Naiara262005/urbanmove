output "events_topic_arn" {
  description = "ARN del topico SNS principal en LocalStack."
  value       = module.messaging.events_topic_arn
}

output "queue_urls" {
  description = "URLs de las colas SQS de consumidores en LocalStack."
  value       = module.messaging.queue_urls
}

output "dlq_urls" {
  description = "URLs de las Dead-Letter Queues en LocalStack."
  value       = module.messaging.dlq_urls
}

output "datalake_bucket_name" {
  description = "Nombre del bucket S3 del Data Lake."
  value       = module.storage.datalake_bucket_name
}

output "processed_events_table_name" {
  description = "Nombre de la tabla DynamoDB de idempotencia."
  value       = module.storage.processed_events_table_name
}

output "availability_table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio availability."
  value       = module.availability_table.table_name
}

output "availability_table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio availability."
  value       = module.availability_table.table_arn
}

output "inventory_table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio inventory."
  value       = module.inventory_table.table_name
}

output "inventory_table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio inventory."
  value       = module.inventory_table.table_arn
}

output "maintenance_table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio maintenance."
  value       = module.maintenance_table.table_name
}

output "maintenance_table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio maintenance."
  value       = module.maintenance_table.table_arn
}

output "relocation_table_name" {
  description = "Nombre de la tabla DynamoDB del microservicio relocation."
  value       = module.relocation_table.table_name
}

output "relocation_table_arn" {
  description = "ARN de la tabla DynamoDB del microservicio relocation."
  value       = module.relocation_table.table_arn
}

output "maintenance_detector_function_name" {
  description = "Nombre de la funcion Lambda de deteccion de mantenimiento."
  value       = module.lambda_maintenance_detector.function_name
}

output "maintenance_detector_function_arn" {
  description = "ARN de la funcion Lambda de deteccion de mantenimiento."
  value       = module.lambda_maintenance_detector.function_arn
}
