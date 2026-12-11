"""Capa de aplicacion del microservicio availability (puertos y casos de uso)."""

from services.availability.application.ports import AvailabilityRepository
from services.availability.application.use_cases import (
    GetVehicleAvailability,
    HandleLifecycleEvent,
    ListAvailableVehicles,
    RegisterVehicleAvailability,
    TransitionVehicleState,
    UpdateVehicleBattery,
)

__all__ = [
    "AvailabilityRepository",
    "GetVehicleAvailability",
    "HandleLifecycleEvent",
    "ListAvailableVehicles",
    "RegisterVehicleAvailability",
    "TransitionVehicleState",
    "UpdateVehicleBattery",
]
