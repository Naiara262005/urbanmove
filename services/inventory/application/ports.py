"""Puertos (Protocols) de la capa de aplicacion de inventory."""

from typing import Protocol

from services.inventory.domain.entities import VehicleAsset
from services.inventory.domain.enums import AdministrativeStatus, VehicleType


class InventoryRepository(Protocol):
    """Puerto de persistencia para los activos del inventario."""

    def create(self, asset: VehicleAsset) -> None:
        """Inserta un nuevo activo de forma atomica; falla si vehicle_id ya existe."""
        ...

    def save(self, asset: VehicleAsset) -> None:
        """Actualiza un activo existente en persistencia."""
        ...

    def get_by_id(self, vehicle_id: str) -> VehicleAsset | None:
        """Devuelve el activo por su identificador o None si no existe."""
        ...

    def list_assets(
        self,
        *,
        zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        administrative_status: AdministrativeStatus | None = None,
    ) -> list[VehicleAsset]:
        """Lista activos aplicando filtros opcionales de zona, tipo y estado."""
        ...
