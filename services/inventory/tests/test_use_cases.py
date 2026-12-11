"""Tests unitarios de los casos de uso de inventory y contrato con availability."""

from datetime import date

import pytest

from services.availability.application import HandleLifecycleEvent
from services.availability.domain import VehicleState
from services.availability.infrastructure import InMemoryAvailabilityRepository
from services.inventory.application import (
    GetVehicleAsset,
    ListVehicleAssets,
    RegisterVehicleAsset,
    UpdateAdministrativeStatus,
)
from services.inventory.domain import (
    AdministrativeStatus,
    VehicleAlreadyDecommissionedError,
    VehicleAlreadyExistsError,
    VehicleNotFoundError,
    VehicleType,
)
from services.inventory.infrastructure import InMemoryInventoryRepository
from shared.events import EventFactory, EventType, InMemoryEventPublisher
from shared.idempotency import InMemoryProcessedEventsStore


def test_register_get_and_list_vehicle_assets() -> None:
    repo = InMemoryInventoryRepository()
    publisher = InMemoryEventPublisher()
    factory = EventFactory(source="inventory")

    register = RegisterVehicleAsset(repo, publisher, factory)
    getter = GetVehicleAsset(repo)
    lister = ListVehicleAssets(repo)

    created = register.execute(
        vehicle_id="bike-100",
        vehicle_type=VehicleType.BICYCLE,
        model="UrbanBike Pro",
        purchase_date=date(2026, 9, 10),
        zone_id="zone-center",
    )
    register.execute(
        vehicle_id="scooter-200",
        vehicle_type=VehicleType.SCOOTER,
        model="UrbanScoot X2",
        purchase_date=date(2026, 9, 11),
        zone_id="zone-port",
        administrative_status=AdministrativeStatus.INACTIVE,
    )

    assert created.vehicle_id == "bike-100"
    assert len(publisher.by_type(EventType.VEHICLE_PURCHASED)) == 2

    with pytest.raises(VehicleAlreadyExistsError):
        register.execute(
            vehicle_id="bike-100",
            vehicle_type=VehicleType.BICYCLE,
            model="UrbanBike Pro",
            purchase_date=date(2026, 9, 10),
            zone_id="zone-center",
        )

    fetched = getter.execute("bike-100")
    assert fetched.model == "UrbanBike Pro"

    with pytest.raises(VehicleNotFoundError):
        getter.execute("missing-id")

    assert [a.vehicle_id for a in lister.execute(zone_id="zone-center")] == ["bike-100"]
    assert [a.vehicle_id for a in lister.execute(vehicle_type=VehicleType.SCOOTER)] == [
        "scooter-200"
    ]
    assert [
        a.vehicle_id for a in lister.execute(administrative_status=AdministrativeStatus.INACTIVE)
    ] == ["scooter-200"]


def test_inventory_events_are_consumed_cleanly_by_availability() -> None:
    """Verifica el contrato de VehiclePurchased y VehicleRetired con availability."""
    inv_repo = InMemoryInventoryRepository()
    inv_publisher = InMemoryEventPublisher()
    inv_factory = EventFactory(source="inventory")

    avail_repo = InMemoryAvailabilityRepository()
    avail_handler = HandleLifecycleEvent(
        repository=avail_repo,
        processed_events_store=InMemoryProcessedEventsStore(),
        event_publisher=InMemoryEventPublisher(),
        event_factory=EventFactory(source="availability"),
    )

    RegisterVehicleAsset(inv_repo, inv_publisher, inv_factory).execute(
        vehicle_id="scooter-sync-1",
        vehicle_type=VehicleType.SCOOTER,
        model="UrbanScoot S5",
        purchase_date=date(2026, 9, 12),
        zone_id="zone-campus",
    )

    purchased_event = inv_publisher.by_type(EventType.VEHICLE_PURCHASED)[0]
    assert purchased_event.payload["vehicle_id"] == "scooter-sync-1"
    assert purchased_event.payload["battery_level"] == 100
    assert avail_handler.execute(purchased_event) is True

    avail_vehicle = avail_repo.get_by_id("scooter-sync-1")
    assert avail_vehicle is not None
    assert avail_vehicle.status == VehicleState.AVAILABLE
    assert avail_vehicle.zone_id == "zone-campus"

    # Cambio a INACTIVE no emite VehicleRetired
    updater = UpdateAdministrativeStatus(inv_repo, inv_publisher, inv_factory)
    updater.execute(
        vehicle_id="scooter-sync-1",
        administrative_status=AdministrativeStatus.INACTIVE,
    )
    assert inv_publisher.by_type(EventType.VEHICLE_RETIRED) == []

    # Baja definitiva DECOMMISSIONED emite VehicleRetired y availability lo retira
    updater.execute(
        vehicle_id="scooter-sync-1",
        administrative_status=AdministrativeStatus.DECOMMISSIONED,
    )
    retired_events = inv_publisher.by_type(EventType.VEHICLE_RETIRED)
    assert len(retired_events) == 1
    assert avail_handler.execute(retired_events[0]) is True

    avail_retired = avail_repo.get_by_id("scooter-sync-1")
    assert avail_retired is not None
    assert avail_retired.status == VehicleState.RETIRED

    # No se puede reactivar un activo DECOMMISSIONED
    with pytest.raises(VehicleAlreadyDecommissionedError):
        updater.execute(
            vehicle_id="scooter-sync-1",
            administrative_status=AdministrativeStatus.ACTIVE,
        )
