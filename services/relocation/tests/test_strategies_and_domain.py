"""Tests unitarios del Strategy Pattern y entidad RelocationOrder."""

from datetime import datetime

import pytest

from services.relocation.domain import (
    InvalidOrderTransitionError,
    InvalidRelocationRouteError,
    RelocationDomainError,
    RelocationOrder,
    RelocationOrderStatus,
    RelocationStrategyName,
    VehicleType,
    ZoneDemandSnapshot,
    get_relocation_strategy,
)


def test_threshold_demand_strategy_follows_official_rule_and_prioritizes() -> None:
    strategy = get_relocation_strategy(RelocationStrategyName.THRESHOLD_DEMAND)
    snapshots = [
        # Deficit critico (< 3 disponibles, > 10 demanda) -> maxima urgencia
        ZoneDemandSnapshot(zone_id="zone-center", available_vehicles=1, recent_demand=25),
        # Deficit moderado (< 3 disponibles, > 10 demanda) -> segunda prioridad
        ZoneDemandSnapshot(zone_id="zone-beach", available_vehicles=2, recent_demand=12),
        # No cumple regla (>= 3 disponibles)
        ZoneDemandSnapshot(zone_id="zone-ok", available_vehicles=3, recent_demand=20),
        # Zona con exceso fuerte (11 - 5 = 6 donables)
        ZoneDemandSnapshot(zone_id="zone-north", available_vehicles=11, recent_demand=2),
        # Zona con exceso menor (8 - 5 = 3 donables)
        ZoneDemandSnapshot(zone_id="zone-port", available_vehicles=8, recent_demand=1),
    ]

    proposals = strategy.propose(snapshots=snapshots, vehicle_type=VehicleType.BICYCLE)

    # zone-center necesita 4 (toma 4 de zone-north, quedando 2 en zone-north)
    # zone-beach necesita 3 (toma 2 restantes de zone-north + 1 de zone-port)
    assert len(proposals) == 3
    assert proposals[0].target_zone_id == "zone-center"
    assert proposals[0].source_zone_id == "zone-north"
    assert proposals[0].quantity == 4
    assert proposals[0].priority == 1

    beach_proposals = [p for p in proposals if p.target_zone_id == "zone-beach"]
    assert len(beach_proposals) == 2
    assert all(p.priority == 2 for p in beach_proposals)
    assert sum(p.quantity for p in beach_proposals) == 3


def test_proportional_deficit_strategy_rebalances_towards_target_capacity() -> None:
    strategy = get_relocation_strategy(RelocationStrategyName.PROPORTIONAL_DEFICIT)
    snapshots = [
        ZoneDemandSnapshot(
            zone_id="zone-a", available_vehicles=1, recent_demand=5, target_capacity=5
        ),
        ZoneDemandSnapshot(
            zone_id="zone-b", available_vehicles=9, recent_demand=2, target_capacity=5
        ),
    ]

    proposals = strategy.propose(snapshots=snapshots, vehicle_type=VehicleType.SCOOTER)

    assert len(proposals) == 1
    assert proposals[0].source_zone_id == "zone-b"
    assert proposals[0].target_zone_id == "zone-a"
    assert proposals[0].quantity == 4


def test_relocation_order_lifecycle_and_illegal_transitions() -> None:
    order = RelocationOrder(
        source_zone_id="zone-north",
        target_zone_id="zone-center",
        vehicle_type=VehicleType.SCOOTER,
        quantity=4,
        reason="High demand in center",
    )
    assert order.status == RelocationOrderStatus.PENDING

    # No se puede completar sin estar IN_PROGRESS
    with pytest.raises(InvalidOrderTransitionError):
        order.complete()

    order.assign("op-maria")
    assert order.status == RelocationOrderStatus.ASSIGNED
    assert order.assigned_operator == "op-maria"

    order.start(notes="Loaded van #2")
    assert order.status == RelocationOrderStatus.IN_PROGRESS

    # No se puede cancelar una orden ya en curso
    with pytest.raises(InvalidOrderTransitionError):
        order.cancel()

    order.complete(notes="Delivered 4 scooters")
    assert order.status == RelocationOrderStatus.COMPLETED
    assert order.completed_at is not None

    with pytest.raises(InvalidOrderTransitionError):
        order.assign("op-other")


def test_relocation_order_validates_route_quantity_and_timestamps() -> None:
    with pytest.raises(InvalidRelocationRouteError, match="different"):
        RelocationOrder(
            source_zone_id="zone-a",
            target_zone_id="zone-a",
            vehicle_type=VehicleType.BICYCLE,
            quantity=3,
            reason="Invalid same zone",
        )

    with pytest.raises(InvalidRelocationRouteError, match="quantity"):
        RelocationOrder(
            source_zone_id="zone-a",
            target_zone_id="zone-b",
            vehicle_type=VehicleType.BICYCLE,
            quantity=0,
            reason="Zero quantity",
        )

    with pytest.raises(RelocationDomainError, match="timezone-aware"):
        RelocationOrder(
            source_zone_id="zone-a",
            target_zone_id="zone-b",
            vehicle_type=VehicleType.BICYCLE,
            quantity=2,
            reason="Naive timestamp",
            created_at=datetime(2026, 9, 10, 12, 0, 0),  # noqa: DTZ001
        )


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"order_id": "   "}, "order_id"),
        ({"source_zone_id": "   "}, "non-empty"),
        ({"target_zone_id": "   "}, "non-empty"),
        ({"reason": "   "}, "reason"),
        ({"priority": 0}, "priority"),
        ({"assigned_operator": "   "}, "assigned_operator"),
    ],
)
def test_relocation_order_defensive_constructor_validations(
    kwargs: dict[str, object],
    match: str,
) -> None:
    base: dict[str, object] = {
        "source_zone_id": "zone-a",
        "target_zone_id": "zone-b",
        "vehicle_type": VehicleType.SCOOTER,
        "quantity": 2,
        "reason": "Rebalance",
    }
    base.update(kwargs)
    with pytest.raises(RelocationDomainError, match=match):
        RelocationOrder(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"zone_id": "  ", "available_vehicles": 1, "recent_demand": 5}, "zone_id"),
        ({"zone_id": "z1", "available_vehicles": -1, "recent_demand": 5}, "available_vehicles"),
        ({"zone_id": "z1", "available_vehicles": 1, "recent_demand": -1}, "recent_demand"),
        (
            {"zone_id": "z1", "available_vehicles": 1, "recent_demand": 5, "target_capacity": 0},
            "target_capacity",
        ),
    ],
)
def test_zone_demand_snapshot_defensive_validations(
    kwargs: dict[str, object],
    match: str,
) -> None:
    with pytest.raises(RelocationDomainError, match=match):
        ZoneDemandSnapshot(**kwargs)  # type: ignore[arg-type]


def test_relocation_order_defensive_method_validations() -> None:
    order = RelocationOrder(
        source_zone_id="zone-a",
        target_zone_id="zone-b",
        vehicle_type=VehicleType.BICYCLE,
        quantity=3,
        reason="Evening peak",
    )
    with pytest.raises(RelocationDomainError, match="operator_id"):
        order.assign("   ")
    with pytest.raises(RelocationDomainError, match="operator_id"):
        order.start(operator_id="   ")

    order.start(operator_id="op-9")
    assert order.assigned_operator == "op-9"
    with pytest.raises(InvalidOrderTransitionError):
        order.start()
