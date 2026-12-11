"""Adaptador en memoria thread-safe de InventoryRepository para tests unitarios."""

from copy import deepcopy
from threading import Lock

from services.inventory.domain.entities import VehicleAsset
from services.inventory.domain.enums import AdministrativeStatus, VehicleType
from services.inventory.domain.exceptions import VehicleAlreadyExistsError


class InMemoryInventoryRepository:
    """Repositorio en memoria que implementa el puerto InventoryRepository."""

    def __init__(self) -> None:
        self._items: dict[str, VehicleAsset] = {}
        self._lock = Lock()

    def create(self, asset: VehicleAsset) -> None:
        with self._lock:
            if asset.vehicle_id in self._items:
                raise VehicleAlreadyExistsError(asset.vehicle_id)
            self._items[asset.vehicle_id] = deepcopy(asset)

    def save(self, asset: VehicleAsset) -> None:
        with self._lock:
            self._items[asset.vehicle_id] = deepcopy(asset)

    def get_by_id(self, vehicle_id: str) -> VehicleAsset | None:
        with self._lock:
            asset = self._items.get(vehicle_id)
            return deepcopy(asset) if asset is not None else None

    def list_assets(
        self,
        *,
        zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        administrative_status: AdministrativeStatus | None = None,
    ) -> list[VehicleAsset]:
        with self._lock:
            results: list[VehicleAsset] = []
            for asset in self._items.values():
                if zone_id is not None and asset.zone_id != zone_id:
                    continue
                if vehicle_type is not None and asset.vehicle_type != vehicle_type:
                    continue
                if (
                    administrative_status is not None
                    and asset.administrative_status != administrative_status
                ):
                    continue
                results.append(deepcopy(asset))
            return results

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
