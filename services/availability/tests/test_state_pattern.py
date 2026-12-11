"""Tests unitarios del State Pattern y entidad VehicleAvailability."""

from datetime import datetime

import pytest

from services.availability.domain import (
    AvailabilityDomainError,
    InvalidBatteryLevelError,
    InvalidStateTransitionError,
    InvalidZoneError,
    VehicleAvailability,
    VehicleState,
    VehicleType,
    get_state_handler,
)


def test_all_nine_mandatory_states_are_registered() -> None:
    expected = {
        "AVAILABLE",
        "RESERVED",
        "IN_USE",
        "LOW_BATTERY",
        "WITHDRAWN",
        "CHARGING",
        "REPAIRING",
        "READY_FOR_SERVICE",
        "RETIRED",
    }
    assert {state.value for state in VehicleState} == expected
    for state in VehicleState:
        handler = get_state_handler(state)
        assert handler.state == state


def test_only_available_state_is_reservable() -> None:
    for state in VehicleState:
        handler = get_state_handler(state)
        assert handler.is_reservable() is (state == VehicleState.AVAILABLE)


def test_happy_path_user_and_maintenance_lifecycle() -> None:
    vehicle = VehicleAvailability(
        vehicle_id="bike-001",
        vehicle_type=VehicleType.BICYCLE,
        zone_id="zone-center",
    )
    assert vehicle.is_reservable is True

    # Flujo usuario: AVAILABLE -> RESERVED -> IN_USE -> LOW_BATTERY
    vehicle.transition_to(VehicleState.RESERVED)
    assert vehicle.status == VehicleState.RESERVED
    assert vehicle.is_reservable is False

    vehicle.transition_to(VehicleState.IN_USE)
    assert vehicle.status == VehicleState.IN_USE

    triggered = vehicle.update_battery(15, low_battery_threshold=20)
    assert triggered is True
    assert vehicle.status == VehicleState.LOW_BATTERY

    # Flujo mantenimiento: LOW_BATTERY -> WITHDRAWN -> CHARGING -> READY_FOR_SERVICE -> AVAILABLE
    vehicle.transition_to(VehicleState.WITHDRAWN)
    vehicle.transition_to(VehicleState.CHARGING)
    vehicle.transition_to(VehicleState.READY_FOR_SERVICE)
    vehicle.transition_to(VehicleState.AVAILABLE, zone_id="zone-north")

    assert vehicle.status == VehicleState.AVAILABLE
    assert vehicle.zone_id == "zone-north"
    assert vehicle.is_reservable is True


def test_repair_and_retire_lifecycle() -> None:
    vehicle = VehicleAvailability(
        vehicle_id="scooter-002",
        vehicle_type=VehicleType.SCOOTER,
        zone_id="zone-port",
    )
    vehicle.transition_to(VehicleState.WITHDRAWN)
    vehicle.transition_to(VehicleState.REPAIRING)
    vehicle.transition_to(VehicleState.RETIRED)

    assert vehicle.status == VehicleState.RETIRED
    assert vehicle.allowed_transitions == frozenset()

    for target in VehicleState:
        with pytest.raises(InvalidStateTransitionError):
            vehicle.transition_to(target)


@pytest.mark.parametrize(
    ("initial", "target"),
    [
        (VehicleState.AVAILABLE, VehicleState.CHARGING),
        (VehicleState.AVAILABLE, VehicleState.REPAIRING),
        (VehicleState.RESERVED, VehicleState.CHARGING),
        (VehicleState.IN_USE, VehicleState.RESERVED),
        (VehicleState.LOW_BATTERY, VehicleState.AVAILABLE),
        (VehicleState.LOW_BATTERY, VehicleState.RESERVED),
        (VehicleState.WITHDRAWN, VehicleState.AVAILABLE),
        (VehicleState.CHARGING, VehicleState.AVAILABLE),
        (VehicleState.REPAIRING, VehicleState.AVAILABLE),
        (VehicleState.READY_FOR_SERVICE, VehicleState.IN_USE),
    ],
)
def test_illegal_transitions_raise_invalid_state_transition_error(
    initial: VehicleState,
    target: VehicleState,
) -> None:
    vehicle = VehicleAvailability(
        vehicle_id="veh-illegal",
        vehicle_type=VehicleType.SCOOTER,
        zone_id="zone-a",
        status=initial,
    )
    with pytest.raises(InvalidStateTransitionError) as exc_info:
        vehicle.transition_to(target)

    assert exc_info.value.current_state == initial
    assert exc_info.value.target_state == target


def test_entity_validation_errors() -> None:
    with pytest.raises(AvailabilityDomainError, match="vehicle_id"):
        VehicleAvailability(vehicle_id="   ", vehicle_type=VehicleType.BICYCLE, zone_id="zone-a")

    with pytest.raises(InvalidZoneError):
        VehicleAvailability(vehicle_id="bike-1", vehicle_type=VehicleType.BICYCLE, zone_id="  ")

    with pytest.raises(InvalidBatteryLevelError):
        VehicleAvailability(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.BICYCLE,
            zone_id="zone-a",
            battery_level=101,
        )

    with pytest.raises(AvailabilityDomainError, match="timezone-aware"):
        VehicleAvailability(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.BICYCLE,
            zone_id="zone-a",
            updated_at=datetime(2026, 9, 10, 12, 0, 0),  # noqa: DTZ001
        )
