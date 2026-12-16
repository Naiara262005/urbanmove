"""Tests unitarios de los casos de uso de availability."""

import pytest

from services.availability.application import (
    GetVehicleAvailability,
    HandleLifecycleEvent,
    ListAvailableVehicles,
    RegisterVehicleAvailability,
    TransitionVehicleState,
    UpdateVehicleBattery,
)
from services.availability.domain import (
    InvalidStateTransitionError,
    VehicleAlreadyExistsError,
    VehicleNotFoundError,
    VehicleState,
    VehicleType,
)
from services.availability.infrastructure import InMemoryAvailabilityRepository
from shared.events import EventFactory, EventType, InMemoryEventPublisher
from shared.idempotency import InMemoryProcessedEventsStore


def test_register_get_and_list_vehicles() -> None:
    repo = InMemoryAvailabilityRepository()
    register = RegisterVehicleAvailability(repo)
    getter = GetVehicleAvailability(repo)
    lister = ListAvailableVehicles(repo)

    register.execute(vehicle_id="bike-1", vehicle_type=VehicleType.BICYCLE, zone_id="zone-a")
    register.execute(
        vehicle_id="scooter-1",
        vehicle_type=VehicleType.SCOOTER,
        zone_id="zone-a",
        status=VehicleState.CHARGING,
    )
    register.execute(vehicle_id="bike-2", vehicle_type=VehicleType.BICYCLE, zone_id="zone-b")

    with pytest.raises(VehicleAlreadyExistsError):
        register.execute(vehicle_id="bike-1", vehicle_type=VehicleType.BICYCLE, zone_id="zone-a")

    fetched = getter.execute("bike-1")
    assert fetched.vehicle_id == "bike-1"
    assert fetched.zone_id == "zone-a"

    with pytest.raises(VehicleNotFoundError):
        getter.execute("does-not-exist")

    available_zone_a = lister.execute(zone_id="zone-a", status=VehicleState.AVAILABLE)
    assert [v.vehicle_id for v in available_zone_a] == ["bike-1"]

    all_zone_a = lister.execute(zone_id="zone-a", status=None)
    assert {v.vehicle_id for v in all_zone_a} == {"bike-1", "scooter-1"}

    scooters = lister.execute(status=None, vehicle_type=VehicleType.SCOOTER)
    assert [v.vehicle_id for v in scooters] == ["scooter-1"]


def test_transition_vehicle_state_use_case() -> None:
    repo = InMemoryAvailabilityRepository()
    RegisterVehicleAvailability(repo).execute(
        vehicle_id="bike-10",
        vehicle_type=VehicleType.BICYCLE,
        zone_id="zone-a",
    )
    transition = TransitionVehicleState(repo)

    updated = transition.execute(vehicle_id="bike-10", target_state=VehicleState.RESERVED)
    assert updated.status == VehicleState.RESERVED

    with pytest.raises(InvalidStateTransitionError):
        transition.execute(vehicle_id="bike-10", target_state=VehicleState.CHARGING)


def test_update_battery_publishes_low_battery_event_once() -> None:
    repo = InMemoryAvailabilityRepository()
    publisher = InMemoryEventPublisher()
    factory = EventFactory(source="availability")

    RegisterVehicleAvailability(repo).execute(
        vehicle_id="scooter-9",
        vehicle_type=VehicleType.SCOOTER,
        zone_id="zone-beach",
        battery_level=80,
    )
    use_case = UpdateVehicleBattery(
        repository=repo,
        event_publisher=publisher,
        event_factory=factory,
        low_battery_threshold=20,
    )

    # Por encima del umbral no emite evento
    v_ok = use_case.execute(vehicle_id="scooter-9", battery_level=50)
    assert v_ok.status == VehicleState.AVAILABLE
    assert publisher.events == []

    # Al bajar del umbral transiciona a LOW_BATTERY y publica VehicleBatteryLow
    v_low = use_case.execute(vehicle_id="scooter-9", battery_level=18)
    assert v_low.status == VehicleState.LOW_BATTERY
    assert len(publisher.by_type(EventType.VEHICLE_BATTERY_LOW)) == 1
    emitted = publisher.events[0]
    assert emitted.payload["vehicle_id"] == "scooter-9"
    assert emitted.payload["battery_level"] == 18

    # Una segunda lectura baja ya en LOW_BATTERY no duplica evento
    use_case.execute(vehicle_id="scooter-9", battery_level=15)
    assert len(publisher.events) == 1


def test_handle_lifecycle_events_with_idempotency() -> None:
    repo = InMemoryAvailabilityRepository()
    store = InMemoryProcessedEventsStore()
    publisher = InMemoryEventPublisher()
    factory = EventFactory(source="availability")
    external_factory = EventFactory(source="reservations")

    handler = HandleLifecycleEvent(
        repository=repo,
        processed_events_store=store,
        event_publisher=publisher,
        event_factory=factory,
        low_battery_threshold=20,
    )

    purchased = external_factory.create(
        EventType.VEHICLE_PURCHASED,
        payload={
            "vehicle_id": "bike-50",
            "vehicle_type": "BICYCLE",
            "zone_id": "zone-1",
            "battery_level": 95,
        },
        correlation_id="corr-flow-1",
    )
    assert handler.execute(purchased) is True
    # Reentrega duplicada del mismo event_id -> ignorada
    assert handler.execute(purchased) is False

    reserved = external_factory.create(
        EventType.VEHICLE_RESERVED,
        payload={"vehicle_id": "bike-50"},
        correlation_id="corr-flow-1",
    )
    assert handler.execute(reserved) is True
    assert repo.get_by_id("bike-50").status == VehicleState.RESERVED  # type: ignore[union-attr]

    ride_started = external_factory.create(
        EventType.RIDE_STARTED,
        payload={"vehicle_id": "bike-50"},
        correlation_id="corr-flow-1",
    )
    assert handler.execute(ride_started) is True

    ride_finished = external_factory.create(
        EventType.RIDE_FINISHED,
        payload={
            "vehicle_id": "bike-50",
            "destination_zone_id": "zone-2",
            "battery_level": 12,
        },
        correlation_id="corr-flow-1",
    )
    assert handler.execute(ride_finished) is True
    vehicle = repo.get_by_id("bike-50")
    assert vehicle is not None
    assert vehicle.zone_id == "zone-2"
    assert vehicle.status == VehicleState.LOW_BATTERY
    assert len(publisher.by_type(EventType.VEHICLE_BATTERY_LOW)) == 1
    assert publisher.events[0].correlation_id == "corr-flow-1"

    withdrawn = external_factory.create(
        EventType.VEHICLE_WITHDRAWN_FOR_MAINTENANCE,
        payload={"vehicle_id": "bike-50"},
        correlation_id="corr-flow-2",
    )
    assert handler.execute(withdrawn) is True

    returned = external_factory.create(
        EventType.VEHICLE_RETURNED_TO_SERVICE,
        payload={"vehicle_id": "bike-50", "zone_id": "zone-1", "battery_level": 100},
        correlation_id="corr-flow-2",
    )
    assert handler.execute(returned) is True
    vehicle = repo.get_by_id("bike-50")
    assert vehicle is not None
    assert vehicle.status == VehicleState.AVAILABLE
    assert vehicle.zone_id == "zone-1"
    assert vehicle.battery_level == 100


def test_handle_lifecycle_event_does_not_mark_processed_when_save_fails() -> None:
    class _FailingSaveRepo(InMemoryAvailabilityRepository):
        def save(self, vehicle) -> None:
            msg = "Simulated DynamoDB write failure"
            raise RuntimeError(msg)

    repo = _FailingSaveRepo()
    store = InMemoryProcessedEventsStore()
    handler = HandleLifecycleEvent(
        repository=repo,
        processed_events_store=store,
        event_publisher=InMemoryEventPublisher(),
        event_factory=EventFactory(source="availability"),
    )
    event = EventFactory(source="inventory").create(
        EventType.VEHICLE_PURCHASED,
        payload={
            "vehicle_id": "bike-err-save",
            "vehicle_type": "BICYCLE",
            "zone_id": "zone-1",
            "battery_level": 100,
        },
    )

    with pytest.raises(RuntimeError, match="Simulated DynamoDB write failure"):
        handler.execute(event)

    assert store.has_been_processed(event.event_id) is False
