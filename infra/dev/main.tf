module "messaging" {
  source = "../modules/messaging"

  environment       = "dev"
  topic_name        = "urbanmove-events"
  max_receive_count = 3

  consumers = {
    history = {
      event_types = [] # Recibe todos los eventos del sistema para auditoria e historial
    }
    analytics-ingest = {
      event_types = [] # Recibe todos los eventos para volcarlos a S3 raw/
    }
    maintenance-detector = {
      event_types = [
        "RideFinished",
        "VehicleBatteryLow",
        "IncidentReported",
      ]
    }
    availability-sync = {
      event_types = [
        "VehiclePurchased",
        "VehicleReserved",
        "ReservationCancelled",
        "ReservationExpired",
        "RideStarted",
        "RideFinished",
        "VehicleWithdrawnForMaintenance",
        "VehicleReturnedToService",
        "VehicleRetired",
      ]
    }
    relocation-sync = {
      event_types = [
        "DemandHotspotDetected",
      ]
    }
  }
}

module "storage" {
  source = "../modules/storage"

  environment          = "dev"
  datalake_bucket_name = var.datalake_bucket_name
  force_destroy        = true
}

module "availability_table" {
  source = "../modules/availability_table"

  environment = "dev"
}

module "inventory_table" {
  source = "../modules/inventory_table"

  environment = "dev"
}

module "maintenance_table" {
  source = "../modules/maintenance_table"

  environment = "dev"
}

module "relocation_table" {
  source = "../modules/relocation_table"

  environment = "dev"
}

module "lambda_maintenance_detector" {
  source = "../modules/lambda_maintenance_detector"

  environment                 = "dev"
  source_queue_arn            = module.messaging.queue_arns["maintenance-detector"]
  processed_events_table_name = module.storage.processed_events_table_name
  maintenance_service_url     = var.maintenance_service_url
  package_zip_path            = "${path.module}/../../lambdas/maintenance_detector/dist/maintenance_detector.zip"
  aws_endpoint_url            = var.localstack_endpoint
}
