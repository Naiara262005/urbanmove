"""Capa de dominio del microservicio availability (sin dependencias externas)."""

from services.availability.domain.entities import VehicleAvailability
from services.availability.domain.enums import VehicleState, VehicleType
from services.availability.domain.exceptions import (
    AvailabilityDomainError,
    InvalidBatteryLevelError,
    InvalidStateTransitionError,
    InvalidZoneError,
    VehicleAlreadyExistsError,
    VehicleNotFoundError,
)
from services.availability.domain.states import VehicleLifecycleState, get_state_handler

__all__ = [
    "AvailabilityDomainError",
    "InvalidBatteryLevelError",
    "InvalidStateTransitionError",
    "InvalidZoneError",
    "VehicleAlreadyExistsError",
    "VehicleAvailability",
    "VehicleLifecycleState",
    "VehicleNotFoundError",
    "VehicleState",
    "VehicleType",
    "get_state_handler",
]
