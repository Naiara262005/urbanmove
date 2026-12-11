"""Capa de dominio del microservicio inventory (sin dependencias externas)."""

from services.inventory.domain.entities import VehicleAsset
from services.inventory.domain.enums import AdministrativeStatus, VehicleType
from services.inventory.domain.exceptions import (
    InvalidZoneError,
    InventoryDomainError,
    VehicleAlreadyDecommissionedError,
    VehicleAlreadyExistsError,
    VehicleNotFoundError,
)

__all__ = [
    "AdministrativeStatus",
    "InvalidZoneError",
    "InventoryDomainError",
    "VehicleAlreadyDecommissionedError",
    "VehicleAlreadyExistsError",
    "VehicleAsset",
    "VehicleNotFoundError",
    "VehicleType",
]
