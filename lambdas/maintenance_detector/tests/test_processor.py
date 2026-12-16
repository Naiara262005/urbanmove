"""Tests unitarios de MaintenanceDetectorProcessor."""

import pytest

from lambdas.maintenance_detector.client import (
    InMemoryMaintenanceClient,
    MaintenanceClientError,
)
from lambdas.maintenance_detector.processor import MaintenanceDetectorProcessor
from shared.events import EventFactory, EventType
from shared.idempotency import InMemoryProcessedEventsStore


def _build_processor(
    *,
    fail_always: bool = False,
) -> tuple[MaintenanceDetectorProcessor, InMemoryMaintenanceClient, InMemoryProcessedEventsStore]:
    client = InMemoryMaintenanceClient(fail_always=fail_always)
    store = InMemoryProcessedEventsStore()
    processor = MaintenanceDetectorProcessor(
        maintenance_client=client,
        processed_events_store=store,
        low_battery_threshold=20,
        max_uses_threshold=25,
    )
    return processor, client, store


def test_battery_low_incident_and_usage_threshold_trigger_maintenance_orders() -> None:
    processor, client, store = _build_processor()
    factory = EventFactory(source="availability")

    # 1. Bateria baja -> RECHARGE
    low_batt = factory.create(
        EventType.VEHICLE_BATTERY_LOW,
        payload={"vehicle_id": "scooter-1", "zone_id": "zone-center", "battery_level": 14},
        correlation_id="corr-batt-1",
    )
    outcome1 = processor.process_event(low_batt)
    assert outcome1.order_created is True
    assert store.has_been_processed(low_batt.event_id) is True

    # 2. Averia reportada -> REPAIR
    incident = factory.create(
        EventType.INCIDENT_REPORTED,
        payload={
            "vehicle_id": "bike-2",
            "zone_id": "zone-port",
            "description": "Broken brake cable",
        },
        correlation_id="corr-inc-2",
    )
    outcome2 = processor.process_event(incident)
    assert outcome2.order_created is True

    # 3. Exceso de usos en RideFinished -> INSPECTION
    overused = factory.create(
        EventType.RIDE_FINISHED,
        payload={
            "vehicle_id": "bike-3",
            "destination_zone_id": "zone-north",
            "battery_level": 80,
            "uses_since_last_inspection": 25,
        },
        correlation_id="corr-uses-3",
    )
    outcome3 = processor.process_event(overused)
    assert outcome3.order_created is True

    # 4. Bateria baja en RideFinished -> RECHARGE
    ride_low_batt = factory.create(
        EventType.RIDE_FINISHED,
        payload={
            "vehicle_id": "scooter-4",
            "destination_zone_id": "zone-beach",
            "battery_level": 18,
            "uses_since_last_inspection": 4,
        },
        correlation_id="corr-ride-4",
    )
    outcome4 = processor.process_event(ride_low_batt)
    assert outcome4.order_created is True

    assert [cmd.task_type for cmd, _ in client.commands] == [
        "RECHARGE",
        "REPAIR",
        "INSPECTION",
        "RECHARGE",
    ]
    assert [corr for _, corr in client.commands] == [
        "corr-batt-1",
        "corr-inc-2",
        "corr-uses-3",
        "corr-ride-4",
    ]


def test_normal_ride_finished_is_skipped_cleanly_without_creating_order() -> None:
    processor, client, store = _build_processor()
    factory = EventFactory(source="rides")

    normal_ride = factory.create(
        EventType.RIDE_FINISHED,
        payload={
            "vehicle_id": "bike-normal",
            "destination_zone_id": "zone-center",
            "battery_level": 75,
            "uses_since_last_inspection": 10,
        },
        correlation_id="corr-normal",
    )
    outcome = processor.process_event(normal_ride)

    assert outcome.skipped is True
    assert outcome.order_created is False
    assert client.commands == []
    assert store.has_been_processed(normal_ride.event_id) is True


def test_duplicate_event_and_already_active_order_are_idempotent() -> None:
    processor, client, _ = _build_processor()
    factory = EventFactory(source="availability")

    first_event = factory.create(
        EventType.VEHICLE_BATTERY_LOW,
        payload={"vehicle_id": "scooter-dup", "zone_id": "zone-a", "battery_level": 15},
    )
    assert processor.process_event(first_event).order_created is True

    # Mismo event_id -> duplicado ignorado sin llamar de nuevo al cliente
    dup_outcome = processor.process_event(first_event)
    assert dup_outcome.duplicate is True
    assert len(client.commands) == 1

    # Distinto event_id sobre el mismo vehiculo ya con orden activa (409) -> idempotente
    second_event = factory.create(
        EventType.INCIDENT_REPORTED,
        payload={"vehicle_id": "scooter-dup", "zone_id": "zone-a", "description": "Scratched"},
    )
    active_outcome = processor.process_event(second_event)
    assert active_outcome.order_already_active is True
    assert active_outcome.order_created is False


def test_temporary_service_failure_does_not_mark_event_as_processed() -> None:
    processor, _, store = _build_processor(fail_always=True)
    factory = EventFactory(source="availability")

    event = factory.create(
        EventType.VEHICLE_BATTERY_LOW,
        payload={"vehicle_id": "scooter-fail", "zone_id": "zone-a", "battery_level": 9},
    )

    with pytest.raises(MaintenanceClientError):
        processor.process_event(event)

    # Al no marcarse como procesado, SQS podra reintentar o enviarlo a la DLQ
    assert store.has_been_processed(event.event_id) is False
