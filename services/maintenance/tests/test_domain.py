"""Tests unitarios de la capa de dominio de maintenance."""

from datetime import datetime

import pytest

from services.maintenance.domain import (
    InvalidBatteryLevelError,
    InvalidOrderTransitionError,
    MaintenanceDomainError,
    MaintenanceOrder,
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)


def test_order_happy_path_lifecycle() -> None:
    order = MaintenanceOrder(
        vehicle_id="bike-001",
        task_type=MaintenanceTaskType.RECHARGE,
        reason="Low battery detected (14%)",
        zone_id="zone-center",
    )

    assert order.status == MaintenanceOrderStatus.OPEN
    assert order.is_active is True

    order.assign("tech-ana")
    assert order.assigned_technician == "tech-ana"

    order.withdraw()
    assert order.status == MaintenanceOrderStatus.WITHDRAWN
    assert order.is_active is True

    order.start_work(notes="Charging at depot A")
    assert order.status == MaintenanceOrderStatus.IN_PROGRESS
    assert order.notes == "Charging at depot A"

    final_battery = order.complete(zone_id="zone-north", battery_level=98, notes="Ready")
    assert final_battery == 98
    assert order.status == MaintenanceOrderStatus.COMPLETED
    assert order.zone_id == "zone-north"
    assert order.completed_at is not None
    assert order.is_active is False


def test_order_cancellation_and_illegal_transitions() -> None:
    order = MaintenanceOrder(
        vehicle_id="scooter-002",
        task_type=MaintenanceTaskType.INSPECTION,
        reason="Scheduled check",
        zone_id="zone-port",
    )

    # No se puede iniciar ni completar sin retirar primero
    with pytest.raises(InvalidOrderTransitionError):
        order.start_work()
    with pytest.raises(InvalidOrderTransitionError):
        order.complete()

    order.cancel(notes="False alarm")
    assert order.status == MaintenanceOrderStatus.CANCELLED
    assert order.is_active is False

    # Una orden cancelada no permite mas transiciones ni asignaciones
    with pytest.raises(InvalidOrderTransitionError):
        order.withdraw()
    with pytest.raises(InvalidOrderTransitionError):
        order.assign("tech-bob")


def test_order_validation_errors() -> None:
    with pytest.raises(MaintenanceDomainError, match="vehicle_id"):
        MaintenanceOrder(
            vehicle_id="  ",
            task_type=MaintenanceTaskType.REPAIR,
            reason="Flat tire",
            zone_id="zone-a",
        )

    with pytest.raises(MaintenanceDomainError, match="reason"):
        MaintenanceOrder(
            vehicle_id="bike-1",
            task_type=MaintenanceTaskType.REPAIR,
            reason="   ",
            zone_id="zone-a",
        )

    with pytest.raises(MaintenanceDomainError, match="timezone-aware"):
        MaintenanceOrder(
            vehicle_id="bike-1",
            task_type=MaintenanceTaskType.REPAIR,
            reason="Brake check",
            zone_id="zone-a",
            created_at=datetime(2026, 9, 10, 10, 0, 0),  # noqa: DTZ001
        )

    order = MaintenanceOrder(
        vehicle_id="bike-1",
        task_type=MaintenanceTaskType.RECHARGE,
        reason="Low battery",
        zone_id="zone-a",
    )
    order.withdraw()
    with pytest.raises(InvalidBatteryLevelError):
        order.complete(battery_level=150)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"order_id": "   "}, "order_id"),
        ({"zone_id": "   "}, "zone_id"),
        ({"assigned_technician": "   "}, "assigned_technician"),
    ],
)
def test_order_defensive_constructor_validations(kwargs: dict[str, object], match: str) -> None:
    base: dict[str, object] = {
        "vehicle_id": "bike-1",
        "task_type": MaintenanceTaskType.REPAIR,
        "reason": "Loose handlebar",
        "zone_id": "zone-a",
    }
    base.update(kwargs)
    with pytest.raises(MaintenanceDomainError, match=match):
        MaintenanceOrder(**base)  # type: ignore[arg-type]


def test_order_defensive_method_validations() -> None:
    order = MaintenanceOrder(
        vehicle_id="bike-2",
        task_type=MaintenanceTaskType.REPAIR,
        reason="Brake noise",
        zone_id="zone-a",
    )
    with pytest.raises(MaintenanceDomainError, match="technician_id"):
        order.assign("   ")
    with pytest.raises(MaintenanceDomainError, match="technician_id"):
        order.withdraw(technician_id="   ")

    order.withdraw(technician_id="tech-1")
    with pytest.raises(InvalidOrderTransitionError):
        order.cancel()
    with pytest.raises(MaintenanceDomainError, match="technician_id"):
        order.start_work(technician_id="   ")

    order.start_work(task_type=MaintenanceTaskType.INSPECTION, technician_id="tech-2")
    assert order.task_type == MaintenanceTaskType.INSPECTION
    assert order.assigned_technician == "tech-2"

    with pytest.raises(MaintenanceDomainError, match="zone_id"):
        order.complete(zone_id="   ")
