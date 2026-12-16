output "function_name" {
  description = "Nombre de la funcion Lambda maintenance_detector."
  value       = aws_lambda_function.maintenance_detector.function_name
}

output "function_arn" {
  description = "ARN de la funcion Lambda maintenance_detector."
  value       = aws_lambda_function.maintenance_detector.arn
}

output "event_source_mapping_uuid" {
  description = "UUID del Event Source Mapping entre SQS y la Lambda."
  value       = aws_lambda_event_source_mapping.sqs_trigger.uuid
}
