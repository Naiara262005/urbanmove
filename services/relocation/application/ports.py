"""Puertos (Protocols) de la capa de aplicacion de relocation."""

from typing import Protocol

from services.relocation.domain.entities import RelocationOrder
from services.relocation.domain.enums import RelocationOrderStatus, VehicleType


class RelocationRepository(Protocol):
    """Puerto de persistencia para las ordenes de recolocacion."""

    def create(self, order: RelocationOrder) -> None:
        """Inserta una nueva orden de forma atomica; falla si order_id ya existe."""
        ...

    def save(self, order: RelocationOrder) -> None:
        """Guarda cambios sobre una orden existente."""
        ...

    def get_by_id(self, order_id: str) -> RelocationOrder | None:
        """Devuelve la orden por su identificador o None si no existe."""
        ...

    def list_orders(
        self,
        *,
        status: RelocationOrderStatus | None = None,
        source_zone_id: str | None = None,
        target_zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        assigned_operator: str | None = None,
    ) -> list[RelocationOrder]:
        """Lista ordenes aplicando filtros opcionales."""
        ...
