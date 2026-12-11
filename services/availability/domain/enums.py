"""Enumeraciones del dominio de disponibilidad."""

from enum import StrEnum


class VehicleState(StrEnum):
    """Los 9 estados obligatorios del ciclo de vida de un vehiculo en UrbanMove."""

    AVAILABLE = "AVAILABLE"
    RESERVED = "RESERVED"
    IN_USE = "IN_USE"
    LOW_BATTERY = "LOW_BATTERY"
    WITHDRAWN = "WITHDRAWN"
    CHARGING = "CHARGING"
    REPAIRING = "REPAIRING"
    READY_FOR_SERVICE = "READY_FOR_SERVICE"
    RETIRED = "RETIRED"


class VehicleType(StrEnum):
    """Tipos de recurso de movilidad gestionados por UrbanMove."""

    BICYCLE = "BICYCLE"
    SCOOTER = "SCOOTER"
