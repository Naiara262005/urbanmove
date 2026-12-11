"""Tests unitarios de los casos de uso de maintenance y contrato con availability."""

import pytest

from services.availability.application import HandleLifecycleEvent
from services.availability.domain import (
    VehicleAvailability,
    VehicleState,
    VehicleType,
)
from services.availability.infrastructure import InMemoryAvailabilityRepository
from services.maintenance.application import (
    AssignMaintenanceOrder,
    CancelMaintenanceOrder,
    CompleteMaintenanceOrder,
    CreateMaintenanceOrder,
    GetMaintenanceOrder,
    ListMaintenanceOrders,
    StartMaintenanceWork,
    WithdrawVehicleForMaintenance,
)
from services.maintenance.domain import (
    ActiveOrderAlreadyExistsError,
    MaintenanceOrderStatus,
    MaintenanceTaskType,
    OrderNotFoundError,
)
from services.maintenance.infrastructure import InMemoryMaintenanceRepository
from shared.events import EventFactory, EventType, InMemoryEventPublisher
from shared.idempotency import InMemoryProcessedEventsStore


def test_maintenance_flow_integrates_with_availability_lifecycle_handler() -> None:
    """Verifica el contrato de VehicleWithdrawnForMaintenance y VehicleReturnedToService."""
    maint_repo = InMemoryMaintenanceRepository()
    maint_publisher = InMemoryEventPublisher()
    maint_factory = EventFactory(source="maintenance")

    avail_repo = InMemoryAvailabilityRepository()
    avail_repo.save(
        VehicleAvailability(
            vehicle_id="scooter-m1",
            vehicle_type=VehicleType.SCOOTER,
            zone_id="zone-beach",
            status=VehicleState.LOW_BATTERY,
            battery_level=12,
        )
    )
    avail_handler = HandleLifecycleEvent(
        repository=avail_repo,
        processed_events_store=InMemoryProcessedEventsStore(),
        event_publisher=InMemoryEventPublisher(),
        event_factory=EventFactory(source="availability"),
    )

    creator = CreateMaintenanceOrder(maint_repo, maint_publisher, maint_factory)
    order = creator.execute(
        vehicle_id="scooter-m1",
        task_type=MaintenanceTaskType.RECHARGE,
        reason="Battery below 20%",
        zone_id="zone-beach",
    )
    assert len(maint_publisher.by_type(EventType.MAINTENANCE_ORDER_CREATED)) == 1

    # No permite abrir una segunda orden activa para el mismo vehiculo
    with pytest.raises(ActiveOrderAlreadyExistsError):
        creator.execute(
            vehicle_id="scooter-m1",
            task_type=MaintenanceTaskType.REPAIR,
            reason="Duplicate order",
            zone_id="zone-beach",
        )

    # Asignacion y retirada -> availability pasa a WITHDRAWN
    AssignMaintenanceOrder(maint_repo).execute(order_id=order.order_id, technician_id="tech-1")
    WithdrawVehicleForMaintenance(maint_repo, maint_publisher, maint_factory).execute(
        order_id=order.order_id
    )
    withdrawn_events = maint_publisher.by_type(EventType.VEHICLE_WITHDRAWN_FOR_MAINTENANCE)
    assert len(withdrawn_events) == 1
    assert avail_handler.execute(withdrawn_events[0]) is True
    assert avail_repo.get_by_id("scooter-m1").status == VehicleState.WITHDRAWN  # type: ignore[union-attr]

    # Inicio de recarga y finalizacion -> availability pasa a AVAILABLE con bateria 100
    StartMaintenanceWork(maint_repo).execute(order_id=order.order_id, notes="Charging started")
    CompleteMaintenanceOrder(maint_repo, maint_publisher, maint_factory).execute(
        order_id=order.order_id,
        zone_id="zone-center",
        battery_level=100,
    )
    returned_events = maint_publisher.by_type(EventType.VEHICLE_RETURNED_TO_SERVICE)
    assert len(returned_events) == 1
    assert avail_handler.execute(returned_events[0]) is True

    restored = avail_repo.get_by_id("scooter-m1")
    assert restored is not None
    assert restored.status == VehicleState.AVAILABLE
    assert restored.zone_id == "zone-center"
    assert restored.battery_level == 100

    # Tras completarse, se puede abrir una nueva orden para el mismo vehiculo
    next_order = creator.execute(
        vehicle_id="scooter-m1",
        task_type=MaintenanceTaskType.INSPECTION,
        reason="Post-recharge check",
        zone_id="zone-center",
    )
    assert next_order.order_id != order.order_id


def test_cancel_releases_active_lock_and_list_filters() -> None:
    repo = InMemoryMaintenanceRepository()
    publisher = InMemoryEventPublisher()
    factory = EventFactory(source="maintenance")

    creator = CreateMaintenanceOrder(repo, publisher, factory)
    canceller = CancelMaintenanceOrder(repo)
    getter = GetMaintenanceOrder(repo)
    lister = ListMaintenanceOrders(repo)

    order1 = creator.execute(
        vehicle_id="bike-77",
        task_type=MaintenanceTaskType.REPAIR,
        reason="Loose chain",
        zone_id="zone-a",
        assigned_technician="tech-2",
    )
    assert getter.execute(order1.order_id).vehicle_id == "bike-77"

    with pytest.raises(OrderNotFoundError):
        getter.execute("unknown-order")

    canceller.execute(order_id=order1.order_id, notes="Duplicate report")

    # El bloqueo activo se libero al cancelar
    order2 = creator.execute(
        vehicle_id="bike-77",
        task_type=MaintenanceTaskType.RECHARGE,
        reason="Low battery",
        zone_id="zone-a",
    )

    cancelled = lister.execute(vehicle_id="bike-77", status=MaintenanceOrderStatus.CANCELLED)
    assert [o.order_id for o in cancelled] == [order1.order_id]

    open_orders = lister.execute(
        task_type=MaintenanceTaskType.RECHARGE,
        status=MaintenanceOrderStatus.OPEN,
    )
    assert [o.order_id for o in open_orders] == [order2.order_id]
