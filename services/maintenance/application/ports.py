"""Puertos (Protocols) de la capa de aplicacion de maintenance."""

from typing import Protocol

from services.maintenance.domain.entities import MaintenanceOrder
from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)


class MaintenanceRepository(Protocol):
    """Puerto de persistencia para las ordenes de mantenimiento."""

    def create(self, order: MaintenanceOrder) -> None:
        """Crea una orden garantizando como maximo una orden activa por vehiculo."""
        ...

    def save(self, order: MaintenanceOrder) -> None:
        """Persiste cambios sobre una orden y libera el bloqueo si deja de estar activa."""
        ...

    def get_by_id(self, order_id: str) -> MaintenanceOrder | None:
        """Devuelve la orden por su identificador o None si no existe."""
        ...

    def list_orders(
        self,
        *,
        vehicle_id: str | None = None,
        status: MaintenanceOrderStatus | None = None,
        task_type: MaintenanceTaskType | None = None,
        assigned_technician: str | None = None,
    ) -> list[MaintenanceOrder]:
        """Lista ordenes aplicando filtros opcionales."""
        ...
