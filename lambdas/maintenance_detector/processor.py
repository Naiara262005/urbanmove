"""Logica de deteccion de mantenimiento e idempotencia por event_id."""

from dataclasses import dataclass
from uuid import UUID

from lambdas.maintenance_detector.client import (
    MaintenanceClient,
    MaintenanceOrderCommand,
)
from shared.events import DomainEvent, EventType
from shared.idempotency import ProcessedEventsStore
from shared.logging import correlation_context, get_logger

_DEFAULT_ZONE_FALLBACK = "zone-unknown"


@dataclass(frozen=True)
class ProcessingOutcome:
    """Resultado estructurado del procesamiento de un evento de dominio."""

    event_id: UUID
    duplicate: bool = False
    order_created: bool = False
    order_already_active: bool = False
    skipped: bool = False
    order_id: str | None = None


class MaintenanceDetectorProcessor:
    """Evalua eventos de bateria, averia y usos para abrir ordenes de mantenimiento."""

    def __init__(
        self,
        *,
        maintenance_client: MaintenanceClient,
        processed_events_store: ProcessedEventsStore,
        low_battery_threshold: int = 20,
        max_uses_threshold: int = 25,
        service_name: str = "lambda-maintenance-detector",
        log_level: str = "INFO",
    ) -> None:
        self._maintenance_client = maintenance_client
        self._processed_events_store = processed_events_store
        self._low_battery_threshold = low_battery_threshold
        self._max_uses_threshold = max_uses_threshold
        self._logger = get_logger(
            name="urbanmove.lambda.maintenance_detector",
            service_name=service_name,
            level=log_level,
        )

    def process_event(self, event: DomainEvent) -> ProcessingOutcome:
        """Procesa un DomainEvent de forma idempotente.

        Si el microservicio maintenance falla temporalmente, NO marca el evento
        como procesado para permitir que SQS reintente y, tras maxReceiveCount,
        lo envie a la Dead-Letter Queue.
        """
        with correlation_context(event.correlation_id):
            if self._processed_events_store.has_been_processed(event.event_id):
                self._logger.info(
                    "Skipping duplicate event",
                    extra={"extra_data": {"event_id": str(event.event_id)}},
                )
                return ProcessingOutcome(event_id=event.event_id, duplicate=True)

            command = self._build_command(event)
            if command is None:
                self._processed_events_store.mark_as_processed(event.event_id)
                return ProcessingOutcome(event_id=event.event_id, skipped=True)

            result = self._maintenance_client.create_order(
                command,
                correlation_id=event.correlation_id,
            )
            self._processed_events_store.mark_as_processed(event.event_id)
            self._logger.info(
                "Maintenance detection handled",
                extra={
                    "extra_data": {
                        "event_id": str(event.event_id),
                        "event_type": event.event_type.value,
                        "vehicle_id": command.vehicle_id,
                        "task_type": command.task_type,
                        "order_created": result.created,
                        "order_already_active": result.already_active,
                    }
                },
            )
            return ProcessingOutcome(
                event_id=event.event_id,
                order_created=result.created,
                order_already_active=result.already_active,
                order_id=result.order_id,
            )

    def _build_command(self, event: DomainEvent) -> MaintenanceOrderCommand | None:
        payload = event.payload
        vehicle_id = str(payload.get("vehicle_id", "")).strip()
        if not vehicle_id:
            return None

        zone_id = (
            str(
                payload.get("destination_zone_id")
                or payload.get("zone_id")
                or _DEFAULT_ZONE_FALLBACK
            ).strip()
            or _DEFAULT_ZONE_FALLBACK
        )

        if event.event_type == EventType.VEHICLE_BATTERY_LOW:
            battery_level = payload.get("battery_level")
            reason = (
                f"Low battery detected ({battery_level}%)"
                if battery_level is not None
                else "Low battery detected"
            )
            return MaintenanceOrderCommand(
                vehicle_id=vehicle_id,
                task_type="RECHARGE",
                reason=reason,
                zone_id=zone_id,
                notes=f"Auto-generated from {event.event_type.value} ({event.event_id})",
            )

        if event.event_type == EventType.INCIDENT_REPORTED:
            description = str(
                payload.get("description") or payload.get("incident_type") or "Vehicle breakdown"
            ).strip()
            return MaintenanceOrderCommand(
                vehicle_id=vehicle_id,
                task_type="REPAIR",
                reason=f"Incident reported: {description}",
                zone_id=zone_id,
                notes=f"Auto-generated from {event.event_type.value} ({event.event_id})",
            )

        if event.event_type == EventType.RIDE_FINISHED:
            battery_level = payload.get("battery_level")
            if (
                isinstance(battery_level, int)
                and not isinstance(battery_level, bool)
                and battery_level <= self._low_battery_threshold
            ):
                return MaintenanceOrderCommand(
                    vehicle_id=vehicle_id,
                    task_type="RECHARGE",
                    reason=f"Low battery after ride ({battery_level}%)",
                    zone_id=zone_id,
                    notes=f"Auto-generated from {event.event_type.value} ({event.event_id})",
                )

            uses = payload.get("uses_since_last_inspection")
            if uses is None:
                uses = payload.get("rides_since_last_maintenance")
            if (
                isinstance(uses, int)
                and not isinstance(uses, bool)
                and uses >= self._max_uses_threshold
            ):
                return MaintenanceOrderCommand(
                    vehicle_id=vehicle_id,
                    task_type="INSPECTION",
                    reason=f"Usage threshold exceeded ({uses} uses since last inspection)",
                    zone_id=zone_id,
                    notes=f"Auto-generated from {event.event_type.value} ({event.event_id})",
                )

        return None
