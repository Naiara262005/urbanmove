"""Punto de entrada AWS Lambda para procesar lotes SQS con ReportBatchItemFailures."""

import json
from typing import Any

from lambdas.maintenance_detector.client import HttpMaintenanceClient
from lambdas.maintenance_detector.config import (
    MaintenanceDetectorSettings,
    get_maintenance_detector_settings,
)
from lambdas.maintenance_detector.processor import MaintenanceDetectorProcessor
from shared.aws import AWSClientFactory
from shared.events import DomainEvent
from shared.idempotency import DynamoDBProcessedEventsStore
from shared.logging import get_logger

_DEFAULT_PROCESSOR: MaintenanceDetectorProcessor | None = None


def parse_sqs_record(record: dict[str, Any]) -> DomainEvent:
    """Deserializa un DomainEvent desde SQS (soporta raw delivery y SNS envelope)."""
    raw_body = record.get("body", "")
    if not isinstance(raw_body, str) or not raw_body.strip():
        msg = "SQS record body must be a non-empty JSON string"
        raise ValueError(msg)

    parsed = json.loads(raw_body)
    if isinstance(parsed, dict) and "Message" in parsed and "event_id" not in parsed:
        return DomainEvent.from_json(str(parsed["Message"]))
    return DomainEvent.from_json(raw_body)


def handle_sqs_event(
    event: dict[str, Any],
    processor: MaintenanceDetectorProcessor,
) -> dict[str, list[dict[str, str]]]:
    """Procesa un evento SQS por lotes y devuelve los itemIdentifiers fallidos."""
    logger = get_logger(
        name="urbanmove.lambda.maintenance_detector.handler",
        service_name="lambda-maintenance-detector",
    )
    failures: list[dict[str, str]] = []

    for record in event.get("Records", []):
        message_id = str(record.get("messageId", "unknown"))
        try:
            domain_event = parse_sqs_record(record)
            processor.process_event(domain_event)
        except Exception:
            logger.exception(
                "Failed to process SQS message; marking as batch item failure",
                extra={"extra_data": {"message_id": message_id}},
            )
            failures.append({"itemIdentifier": message_id})

    return {"batchItemFailures": failures}


def build_default_processor(
    settings: MaintenanceDetectorSettings | None = None,
) -> MaintenanceDetectorProcessor:
    """Construye el processor con adaptadores reales (DynamoDB + HTTP)."""
    resolved = settings or get_maintenance_detector_settings()
    aws_factory = AWSClientFactory(resolved)
    dynamodb = aws_factory.create_resource("dynamodb")
    processed_store = DynamoDBProcessedEventsStore(
        table=dynamodb.Table(resolved.processed_events_table_name),
    )
    client = HttpMaintenanceClient(
        base_url=resolved.maintenance_service_url,
        timeout_seconds=resolved.http_timeout_seconds,
        max_retries=resolved.http_max_retries,
        backoff_seconds=resolved.http_backoff_seconds,
    )
    return MaintenanceDetectorProcessor(
        maintenance_client=client,
        processed_events_store=processed_store,
        low_battery_threshold=resolved.low_battery_threshold,
        max_uses_threshold=resolved.maintenance_max_uses_threshold,
        service_name=resolved.service_name,
        log_level=resolved.log_level,
    )


def lambda_handler(
    event: dict[str, Any],
    _context: Any,
    *,
    processor: MaintenanceDetectorProcessor | None = None,
) -> dict[str, list[dict[str, str]]]:
    """Handler oficial de AWS Lambda (SQS Event Source Mapping)."""
    global _DEFAULT_PROCESSOR
    if processor is not None:
        return handle_sqs_event(event, processor)
    if _DEFAULT_PROCESSOR is None:
        _DEFAULT_PROCESSOR = build_default_processor()
    return handle_sqs_event(event, _DEFAULT_PROCESSOR)
