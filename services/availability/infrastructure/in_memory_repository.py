"""Adaptador en memoria thread-safe de AvailabilityRepository para tests unitarios."""

from copy import deepcopy
from threading import Lock

from services.availability.domain.entities import VehicleAvailability
from services.availability.domain.enums import VehicleState, VehicleType


class InMemoryAvailabilityRepository:
    """Repositorio en memoria que implementa el puerto AvailabilityRepository."""

    def __init__(self) -> None:
        self._items: dict[str, VehicleAvailability] = {}
        self._lock = Lock()

    def save(self, vehicle: VehicleAvailability) -> None:
        with self._lock:
            self._items[vehicle.vehicle_id] = deepcopy(vehicle)

    def get_by_id(self, vehicle_id: str) -> VehicleAvailability | None:
        with self._lock:
            vehicle = self._items.get(vehicle_id)
            return deepcopy(vehicle) if vehicle is not None else None

    def list_vehicles(
        self,
        *,
        zone_id: str | None = None,
        status: VehicleState | None = None,
        vehicle_type: VehicleType | None = None,
    ) -> list[VehicleAvailability]:
        with self._lock:
            results: list[VehicleAvailability] = []
            for vehicle in self._items.values():
                if zone_id is not None and vehicle.zone_id != zone_id:
                    continue
                if status is not None and vehicle.status != status:
                    continue
                if vehicle_type is not None and vehicle.vehicle_type != vehicle_type:
                    continue
                results.append(deepcopy(vehicle))
            return results

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
