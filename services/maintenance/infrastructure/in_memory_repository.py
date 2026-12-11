"""Adaptador en memoria thread-safe de MaintenanceRepository para tests unitarios."""

from copy import deepcopy
from threading import Lock

from services.maintenance.domain.entities import MaintenanceOrder
from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)
from services.maintenance.domain.exceptions import ActiveOrderAlreadyExistsError


class InMemoryMaintenanceRepository:
    """Repositorio en memoria que impide ordenes activas duplicadas por vehiculo."""

    def __init__(self) -> None:
        self._orders: dict[str, MaintenanceOrder] = {}
        self._active_vehicle_locks: dict[str, str] = {}
        self._lock = Lock()

    def create(self, order: MaintenanceOrder) -> None:
        with self._lock:
            if order.is_active and order.vehicle_id in self._active_vehicle_locks:
                raise ActiveOrderAlreadyExistsError(order.vehicle_id)
            self._orders[order.order_id] = deepcopy(order)
            if order.is_active:
                self._active_vehicle_locks[order.vehicle_id] = order.order_id

    def save(self, order: MaintenanceOrder) -> None:
        with self._lock:
            self._orders[order.order_id] = deepcopy(order)
            if not order.is_active:
                if self._active_vehicle_locks.get(order.vehicle_id) == order.order_id:
                    del self._active_vehicle_locks[order.vehicle_id]
            else:
                self._active_vehicle_locks[order.vehicle_id] = order.order_id

    def get_by_id(self, order_id: str) -> MaintenanceOrder | None:
        with self._lock:
            order = self._orders.get(order_id)
            return deepcopy(order) if order is not None else None

    def list_orders(
        self,
        *,
        vehicle_id: str | None = None,
        status: MaintenanceOrderStatus | None = None,
        task_type: MaintenanceTaskType | None = None,
        assigned_technician: str | None = None,
    ) -> list[MaintenanceOrder]:
        with self._lock:
            results: list[MaintenanceOrder] = []
            for order in self._orders.values():
                if vehicle_id is not None and order.vehicle_id != vehicle_id:
                    continue
                if status is not None and order.status != status:
                    continue
                if task_type is not None and order.task_type != task_type:
                    continue
                if (
                    assigned_technician is not None
                    and order.assigned_technician != assigned_technician
                ):
                    continue
                results.append(deepcopy(order))
            return results

    def clear(self) -> None:
        with self._lock:
            self._orders.clear()
            self._active_vehicle_locks.clear()
