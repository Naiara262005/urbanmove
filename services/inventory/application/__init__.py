"""Capa de aplicacion del microservicio inventory (puertos y casos de uso)."""

from services.inventory.application.ports import InventoryRepository
from services.inventory.application.use_cases import (
    GetVehicleAsset,
    ListVehicleAssets,
    RegisterVehicleAsset,
    UpdateAdministrativeStatus,
)

__all__ = [
    "GetVehicleAsset",
    "InventoryRepository",
    "ListVehicleAssets",
    "RegisterVehicleAsset",
    "UpdateAdministrativeStatus",
]
