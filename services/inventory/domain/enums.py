"""Enumeraciones del dominio de inventario de activos."""

from enum import StrEnum


class VehicleType(StrEnum):
    """Tipos de recurso de movilidad registrados como activos."""

    BICYCLE = "BICYCLE"
    SCOOTER = "SCOOTER"


class AdministrativeStatus(StrEnum):
    """Estado administrativo del activo dentro del inventario."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    DECOMMISSIONED = "DECOMMISSIONED"
