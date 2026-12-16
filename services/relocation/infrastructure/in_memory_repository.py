"""Adaptador en memoria thread-safe de RelocationRepository para tests unitarios."""

from copy import deepcopy
from threading import Lock

from services.relocation.domain.entities import RelocationOrder
from services.relocation.domain.enums import RelocationOrderStatus, VehicleType
from services.relocation.domain.exceptions import DuplicateOrderError


class InMemoryRelocationRepository:
    """Repositorio en memoria que implementa el puerto RelocationRepository."""

    def __init__(self) -> None:
        self._orders: dict[str, RelocationOrder] = {}
        self._lock = Lock()

    def create(self, order: RelocationOrder) -> None:
        with self._lock:
            if order.order_id in self._orders:
                raise DuplicateOrderError(order.order_id)
            self._orders[order.order_id] = deepcopy(order)

    def save(self, order: RelocationOrder) -> None:
        with self._lock:
            self._orders[order.order_id] = deepcopy(order)

    def get_by_id(self, order_id: str) -> RelocationOrder | None:
        with self._lock:
            order = self._orders.get(order_id)
            return deepcopy(order) if order is not None else None

    def list_orders(
        self,
        *,
        status: RelocationOrderStatus | None = None,
        source_zone_id: str | None = None,
        target_zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        assigned_operator: str | None = None,
    ) -> list[RelocationOrder]:
        with self._lock:
            results: list[RelocationOrder] = []
            for order in self._orders.values():
                if status is not None and order.status != status:
                    continue
                if source_zone_id is not None and order.source_zone_id != source_zone_id:
                    continue
                if target_zone_id is not None and order.target_zone_id != target_zone_id:
                    continue
                if vehicle_type is not None and order.vehicle_type != vehicle_type:
                    continue
                if assigned_operator is not None and order.assigned_operator != assigned_operator:
                    continue
                results.append(deepcopy(order))
            return results

    def clear(self) -> None:
        with self._lock:
            self._orders.clear()
