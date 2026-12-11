"""Excepciones de negocio del microservicio availability."""

from services.availability.domain.enums import VehicleState


class AvailabilityDomainError(Exception):
    """Excepcion base del dominio de disponibilidad."""


class InvalidStateTransitionError(AvailabilityDomainError):
    """Se lanza cuando se intenta una transicion no permitida entre estados."""

    def __init__(self, current_state: VehicleState, target_state: VehicleState) -> None:
        self.current_state = current_state
        self.target_state = target_state
        super().__init__(
            f"Invalid state transition from {current_state.value} to {target_state.value}"
        )


class VehicleNotFoundError(AvailabilityDomainError):
    """Se lanza cuando el vehiculo solicitado no existe en disponibilidad."""

    def __init__(self, vehicle_id: str) -> None:
        self.vehicle_id = vehicle_id
        super().__init__(f"Vehicle '{vehicle_id}' was not found")


class VehicleAlreadyExistsError(AvailabilityDomainError):
    """Se lanza al intentar registrar un vehiculo cuyo identificador ya existe."""

    def __init__(self, vehicle_id: str) -> None:
        self.vehicle_id = vehicle_id
        super().__init__(f"Vehicle '{vehicle_id}' already exists")


class InvalidBatteryLevelError(AvailabilityDomainError):
    """Se lanza cuando el nivel de bateria esta fuera del rango [0, 100]."""

    def __init__(self, battery_level: int) -> None:
        self.battery_level = battery_level
        super().__init__(f"Battery level must be between 0 and 100, got {battery_level}")


class InvalidZoneError(AvailabilityDomainError):
    """Se lanza cuando el identificador de zona es vacio o invalido."""

    def __init__(self, zone_id: str) -> None:
        self.zone_id = zone_id
        super().__init__("zone_id must be a non-empty string")
