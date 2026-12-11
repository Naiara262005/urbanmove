"""Casos de uso del microservicio inventory (1 clase por operacion)."""

from datetime import date

from services.inventory.application.ports import InventoryRepository
from services.inventory.domain.entities import VehicleAsset
from services.inventory.domain.enums import AdministrativeStatus, VehicleType
from services.inventory.domain.exceptions import VehicleNotFoundError
from shared.events import EventFactory, EventPublisher, EventType

_INITIAL_BATTERY_LEVEL = 100


class RegisterVehicleAsset:
    """Registra la compra/incorporacion de un activo y publica VehiclePurchased."""

    def __init__(
        self,
        repository: InventoryRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory

    def execute(
        self,
        *,
        vehicle_id: str,
        vehicle_type: VehicleType,
        model: str,
        purchase_date: date,
        zone_id: str,
        administrative_status: AdministrativeStatus = AdministrativeStatus.ACTIVE,
    ) -> VehicleAsset:
        asset = VehicleAsset(
            vehicle_id=vehicle_id,
            vehicle_type=vehicle_type,
            model=model,
            purchase_date=purchase_date,
            zone_id=zone_id,
            administrative_status=administrative_status,
        )
        self._repository.create(asset)

        event = self._event_factory.create(
            event_type=EventType.VEHICLE_PURCHASED,
            payload={
                "vehicle_id": asset.vehicle_id,
                "vehicle_type": asset.vehicle_type.value,
                "model": asset.model,
                "purchase_date": asset.purchase_date.isoformat(),
                "zone_id": asset.zone_id,
                "administrative_status": asset.administrative_status.value,
                "battery_level": _INITIAL_BATTERY_LEVEL,
            },
        )
        self._event_publisher.publish(event)
        return asset


class GetVehicleAsset:
    """Obtiene un activo del inventario por su identificador."""

    def __init__(self, repository: InventoryRepository) -> None:
        self._repository = repository

    def execute(self, vehicle_id: str) -> VehicleAsset:
        asset = self._repository.get_by_id(vehicle_id.strip())
        if asset is None:
            raise VehicleNotFoundError(vehicle_id)
        return asset


class ListVehicleAssets:
    """Consulta activos filtrados por zona, tipo y estado administrativo."""

    def __init__(self, repository: InventoryRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        administrative_status: AdministrativeStatus | None = None,
    ) -> list[VehicleAsset]:
        return self._repository.list_assets(
            zone_id=zone_id.strip() if zone_id is not None else None,
            vehicle_type=vehicle_type,
            administrative_status=administrative_status,
        )


class UpdateAdministrativeStatus:
    """Actualiza el estado administrativo de un activo y publica VehicleRetired en baja."""

    def __init__(
        self,
        repository: InventoryRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory

    def execute(
        self,
        *,
        vehicle_id: str,
        administrative_status: AdministrativeStatus,
    ) -> VehicleAsset:
        asset = self._repository.get_by_id(vehicle_id.strip())
        if asset is None:
            raise VehicleNotFoundError(vehicle_id)

        became_decommissioned = asset.update_administrative_status(administrative_status)
        self._repository.save(asset)

        if became_decommissioned:
            event = self._event_factory.create(
                event_type=EventType.VEHICLE_RETIRED,
                payload={
                    "vehicle_id": asset.vehicle_id,
                    "vehicle_type": asset.vehicle_type.value,
                    "zone_id": asset.zone_id,
                    "administrative_status": asset.administrative_status.value,
                },
            )
            self._event_publisher.publish(event)

        return asset
