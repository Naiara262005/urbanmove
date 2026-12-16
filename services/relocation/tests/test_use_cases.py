"""Tests unitarios de los casos de uso de relocation e idempotencia de eventos."""

import pytest

from services.relocation.application import (
    AssignRelocationOrder,
    CancelRelocationOrder,
    CompleteRelocationOrder,
    CreateRelocationOrder,
    GetRelocationOrder,
    HandleDemandHotspotEvent,
    ListRelocationOrders,
    PlanRelocationsFromDemand,
    StartRelocationOrder,
)
from services.relocation.domain import (
    OrderNotFoundError,
    RelocationOrderStatus,
    RelocationStrategyName,
    VehicleType,
    ZoneDemandSnapshot,
)
from services.relocation.infrastructure import InMemoryRelocationRepository
from shared.events import EventFactory, EventType, InMemoryEventPublisher
from shared.idempotency import InMemoryProcessedEventsStore


def test_create_transition_complete_and_cancel_use_cases() -> None:
    repo = InMemoryRelocationRepository()
    publisher = InMemoryEventPublisher()
    factory = EventFactory(source="relocation")

    creator = CreateRelocationOrder(repo, publisher, factory)
    getter = GetRelocationOrder(repo)
    lister = ListRelocationOrders(repo)

    order = creator.execute(
        source_zone_id="zone-north",
        target_zone_id="zone-center",
        vehicle_type=VehicleType.BICYCLE,
        quantity=3,
        reason="Manual rebalance",
    )
    assert len(publisher.by_type(EventType.RELOCATION_ORDER_CREATED)) == 1
    assert getter.execute(order.order_id).source_zone_id == "zone-north"

    with pytest.raises(OrderNotFoundError):
        getter.execute("missing-id")

    AssignRelocationOrder(repo).execute(order_id=order.order_id, operator_id="op-1")
    StartRelocationOrder(repo).execute(order_id=order.order_id, notes="On the way")
    completed = CompleteRelocationOrder(repo, publisher, factory).execute(
        order_id=order.order_id, notes="Done"
    )
    assert completed.status == RelocationOrderStatus.COMPLETED
    assert len(publisher.by_type(EventType.RELOCATION_ORDER_COMPLETED)) == 1

    # Cancelacion de otra orden
    other = creator.execute(
        source_zone_id="zone-port",
        target_zone_id="zone-beach",
        vehicle_type=VehicleType.SCOOTER,
        quantity=2,
        reason="Extra stock",
    )
    CancelRelocationOrder(repo).execute(order_id=other.order_id, notes="Not needed")

    completed_orders = lister.execute(status=RelocationOrderStatus.COMPLETED)
    assert [o.order_id for o in completed_orders] == [order.order_id]


def test_plan_relocations_and_idempotent_demand_hotspot_handler() -> None:
    repo = InMemoryRelocationRepository()
    publisher = InMemoryEventPublisher()
    factory = EventFactory(source="relocation")
    store = InMemoryProcessedEventsStore()

    creator = CreateRelocationOrder(repo, publisher, factory)
    planner = PlanRelocationsFromDemand(creator)
    handler = HandleDemandHotspotEvent(store, creator, planner)

    # Planificacion directa usando Strategy Pattern
    planned = planner.execute(
        snapshots=[
            ZoneDemandSnapshot(zone_id="zone-center", available_vehicles=1, recent_demand=18),
            ZoneDemandSnapshot(zone_id="zone-north", available_vehicles=10, recent_demand=2),
        ],
        vehicle_type=VehicleType.SCOOTER,
        strategy_name=RelocationStrategyName.THRESHOLD_DEMAND,
    )
    assert len(planned) == 1
    assert planned[0].source_zone_id == "zone-north"
    assert planned[0].target_zone_id == "zone-center"

    # Consumo idempotente de DemandHotspotDetected
    analytics_factory = EventFactory(source="lambda_datamarts_and_relocation")
    hotspot_event = analytics_factory.create(
        EventType.DEMAND_HOTSPOT_DETECTED,
        payload={
            "source_zone_id": "zone-port",
            "target_zone_id": "zone-campus",
            "vehicle_type": "BICYCLE",
            "quantity": 4,
            "reason": "Campus morning peak",
        },
        correlation_id="corr-hotspot-1",
    )

    first_result = handler.execute(hotspot_event)
    assert first_result.processed is True
    assert first_result.duplicate is False
    assert len(first_result.created_order_ids) == 1

    # Reentrega duplicada del mismo event_id -> ignorada sin error ni nueva orden
    second_result = handler.execute(hotspot_event)
    assert second_result.processed is False
    assert second_result.duplicate is True
    assert second_result.created_order_ids == []

    created_events = publisher.by_type(EventType.RELOCATION_ORDER_CREATED)
    assert len(created_events) == 2
    assert created_events[-1].correlation_id == "corr-hotspot-1"


def test_handle_demand_hotspot_does_not_mark_processed_when_persist_fails() -> None:
    class _FailingCreateRepo(InMemoryRelocationRepository):
        def create(self, order) -> None:
            msg = "Simulated DynamoDB write failure"
            raise RuntimeError(msg)

    repo = _FailingCreateRepo()
    publisher = InMemoryEventPublisher()
    factory = EventFactory(source="relocation")
    store = InMemoryProcessedEventsStore()

    creator = CreateRelocationOrder(repo, publisher, factory)
    planner = PlanRelocationsFromDemand(creator)
    handler = HandleDemandHotspotEvent(store, creator, planner)

    hotspot_event = EventFactory(source="lambda_datamarts_and_relocation").create(
        EventType.DEMAND_HOTSPOT_DETECTED,
        payload={
            "source_zone_id": "zone-port",
            "target_zone_id": "zone-campus",
            "vehicle_type": "BICYCLE",
            "quantity": 3,
        },
    )

    with pytest.raises(RuntimeError, match="Simulated DynamoDB write failure"):
        handler.execute(hotspot_event)

    assert store.has_been_processed(hotspot_event.event_id) is False
