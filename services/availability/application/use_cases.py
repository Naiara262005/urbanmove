"""Casos de uso del microservicio availability (1 clase por operacion)."""

from services.availability.application.ports import AvailabilityRepository
from services.availability.domain.entities import VehicleAvailability
from services.availability.domain.enums import VehicleState, VehicleType
from services.availability.domain.exceptions import (
    AvailabilityDomainError,
    VehicleAlreadyExistsError,
    VehicleNotFoundError,
)
from shared.events import DomainEvent, EventFactory, EventPublisher, EventType
from shared.idempotency import ProcessedEventsStore


class RegisterVehicleAvailability:
    """Registra un nuevo vehiculo en el catalogo de disponibilidad."""

    def __init__(self, repository: AvailabilityRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        vehicle_id: str,
        vehicle_type: VehicleType,
        zone_id: str,
        battery_level: int = 100,
        status: VehicleState = VehicleState.AVAILABLE,
    ) -> VehicleAvailability:
        normalized_id = vehicle_id.strip()
        if self._repository.get_by_id(normalized_id) is not None:
            raise VehicleAlreadyExistsError(normalized_id)

        vehicle = VehicleAvailability(
            vehicle_id=normalized_id,
            vehicle_type=vehicle_type,
            zone_id=zone_id,
            status=status,
            battery_level=battery_level,
        )
        self._repository.save(vehicle)
        return vehicle


class GetVehicleAvailability:
    """Obtiene el estado de disponibilidad actual de un vehiculo."""

    def __init__(self, repository: AvailabilityRepository) -> None:
        self._repository = repository

    def execute(self, vehicle_id: str) -> VehicleAvailability:
        vehicle = self._repository.get_by_id(vehicle_id.strip())
        if vehicle is None:
            raise VehicleNotFoundError(vehicle_id)
        return vehicle


class ListAvailableVehicles:
    """Consulta vehiculos filtrados por zona, estado y tipo."""

    def __init__(self, repository: AvailabilityRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        zone_id: str | None = None,
        status: VehicleState | None = VehicleState.AVAILABLE,
        vehicle_type: VehicleType | None = None,
    ) -> list[VehicleAvailability]:
        return self._repository.list_vehicles(
            zone_id=zone_id.strip() if zone_id is not None else None,
            status=status,
            vehicle_type=vehicle_type,
        )


class TransitionVehicleState:
    """Valida y ejecuta una transicion de estado usando el State Pattern."""

    def __init__(self, repository: AvailabilityRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        vehicle_id: str,
        target_state: VehicleState,
        zone_id: str | None = None,
    ) -> VehicleAvailability:
        vehicle = self._repository.get_by_id(vehicle_id.strip())
        if vehicle is None:
            raise VehicleNotFoundError(vehicle_id)

        vehicle.transition_to(target_state, zone_id=zone_id)
        self._repository.save(vehicle)
        return vehicle


class UpdateVehicleBattery:
    """Actualiza la bateria de un vehiculo y emite VehicleBatteryLow si cruza el umbral."""

    def __init__(
        self,
        repository: AvailabilityRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
        low_battery_threshold: int = 20,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory
        self._low_battery_threshold = low_battery_threshold

    def execute(self, *, vehicle_id: str, battery_level: int) -> VehicleAvailability:
        vehicle = self._repository.get_by_id(vehicle_id.strip())
        if vehicle is None:
            raise VehicleNotFoundError(vehicle_id)

        became_low_battery = vehicle.update_battery(
            battery_level,
            low_battery_threshold=self._low_battery_threshold,
        )
        self._repository.save(vehicle)

        if became_low_battery:
            event = self._event_factory.create(
                event_type=EventType.VEHICLE_BATTERY_LOW,
                payload={
                    "vehicle_id": vehicle.vehicle_id,
                    "vehicle_type": vehicle.vehicle_type.value,
                    "zone_id": vehicle.zone_id,
                    "battery_level": vehicle.battery_level,
                    "threshold": self._low_battery_threshold,
                },
            )
            self._event_publisher.publish(event)

        return vehicle


_EVENT_TARGET_STATE: dict[EventType, VehicleState] = {
    EventType.VEHICLE_RESERVED: VehicleState.RESERVED,
    EventType.RESERVATION_CANCELLED: VehicleState.AVAILABLE,
    EventType.RESERVATION_EXPIRED: VehicleState.AVAILABLE,
    EventType.RIDE_STARTED: VehicleState.IN_USE,
    EventType.RIDE_FINISHED: VehicleState.AVAILABLE,
    EventType.VEHICLE_WITHDRAWN_FOR_MAINTENANCE: VehicleState.WITHDRAWN,
    EventType.VEHICLE_RETURNED_TO_SERVICE: VehicleState.AVAILABLE,
    EventType.VEHICLE_RETIRED: VehicleState.RETIRED,
}


class HandleLifecycleEvent:
    """Procesa de forma idempotente eventos del bus que alteran la disponibilidad."""

    def __init__(
        self,
        repository: AvailabilityRepository,
        processed_events_store: ProcessedEventsStore,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
        low_battery_threshold: int = 20,
    ) -> None:
        self._repository = repository
        self._processed_events_store = processed_events_store
        self._event_publisher = event_publisher
        self._event_factory = event_factory
        self._low_battery_threshold = low_battery_threshold

    def execute(self, event: DomainEvent) -> bool:
        """Aplica el evento si no fue procesado antes.

        Returns:
            True si el evento se proceso ahora; False si era duplicado o no aplica.
        """
        if self._processed_events_store.has_been_processed(event.event_id):
            return False

        if event.event_type == EventType.VEHICLE_PURCHASED:
            self._handle_vehicle_purchased(event)
            self._processed_events_store.mark_as_processed(event.event_id)
            return True

        target_state = _EVENT_TARGET_STATE.get(event.event_type)
        if target_state is None:
            self._processed_events_store.mark_as_processed(event.event_id)
            return False

        vehicle_id = str(event.payload.get("vehicle_id", "")).strip()
        if not vehicle_id:
            msg = f"Event {event.event_type.value} requires 'vehicle_id' in payload"
            raise AvailabilityDomainError(msg)

        vehicle = self._repository.get_by_id(vehicle_id)
        if vehicle is None:
            raise VehicleNotFoundError(vehicle_id)

        destination_zone = event.payload.get("destination_zone_id") or event.payload.get("zone_id")
        zone_override = str(destination_zone).strip() if destination_zone is not None else None

        if event.event_type == EventType.VEHICLE_RETURNED_TO_SERVICE and (
            vehicle.status != VehicleState.READY_FOR_SERVICE
            and VehicleState.READY_FOR_SERVICE in vehicle.allowed_transitions
        ):
            vehicle.transition_to(VehicleState.READY_FOR_SERVICE, zone_id=zone_override)

        vehicle.transition_to(target_state, zone_id=zone_override)

        battery_after = event.payload.get("battery_level")
        became_low_battery = False
        if isinstance(battery_after, int):
            became_low_battery = vehicle.update_battery(
                battery_after,
                low_battery_threshold=self._low_battery_threshold,
            )

        self._repository.save(vehicle)
        self._processed_events_store.mark_as_processed(event.event_id)

        if became_low_battery:
            low_battery_event = self._event_factory.create(
                event_type=EventType.VEHICLE_BATTERY_LOW,
                payload={
                    "vehicle_id": vehicle.vehicle_id,
                    "vehicle_type": vehicle.vehicle_type.value,
                    "zone_id": vehicle.zone_id,
                    "battery_level": vehicle.battery_level,
                    "threshold": self._low_battery_threshold,
                },
                correlation_id=event.correlation_id,
            )
            self._event_publisher.publish(low_battery_event)

        return True

    def _handle_vehicle_purchased(self, event: DomainEvent) -> None:
        vehicle_id = str(event.payload.get("vehicle_id", "")).strip()
        zone_id = str(event.payload.get("zone_id", "")).strip()
        raw_type = str(event.payload.get("vehicle_type", VehicleType.BICYCLE.value)).upper()
        battery_level = int(event.payload.get("battery_level", 100))

        if self._repository.get_by_id(vehicle_id) is not None:
            return

        vehicle = VehicleAvailability(
            vehicle_id=vehicle_id,
            vehicle_type=VehicleType(raw_type),
            zone_id=zone_id,
            status=VehicleState.AVAILABLE,
            battery_level=battery_level,
        )
        self._repository.save(vehicle)
