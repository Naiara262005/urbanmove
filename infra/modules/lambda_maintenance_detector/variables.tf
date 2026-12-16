variable "environment" {
  description = "Entorno de despliegue (dev o prod)."
  type        = string
}

variable "source_queue_arn" {
  description = "ARN de la cola SQS urbanmove-maintenance-detector-<env> (con DLQ)."
  type        = string
}

variable "processed_events_table_name" {
  description = "Nombre de la tabla DynamoDB de idempotencia."
  type        = string
}

variable "maintenance_service_url" {
  description = "URL base del microservicio maintenance."
  type        = string
}

variable "package_zip_path" {
  description = "Ruta al paquete ZIP generado por lambdas/maintenance_detector/package.py."
  type        = string
}

variable "role_arn" {
  description = "ARN del rol IAM (en AWS Academy pasar el ARN de LabRole; vacio en LocalStack)."
  type        = string
  default     = ""
}

variable "aws_endpoint_url" {
  description = "Endpoint opcional de LocalStack (vacio en AWS real)."
  type        = string
  default     = ""
}

variable "low_battery_threshold" {
  description = "Umbral de bateria baja para abrir orden RECHARGE."
  type        = number
  default     = 20
}

variable "max_uses_threshold" {
  description = "Numero de usos desde la ultima revision para abrir orden INSPECTION."
  type        = number
  default     = 25
}

variable "batch_size" {
  description = "Tamano maximo de lote SQS entregado a la Lambda."
  type        = number
  default     = 10
}
