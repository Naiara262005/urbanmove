"""Tests unitarios de la capa de dominio de inventory."""

from datetime import date, datetime

import pytest

from services.inventory.domain import (
    AdministrativeStatus,
    InvalidZoneError,
    InventoryDomainError,
    VehicleAlreadyDecommissionedError,
    VehicleAsset,
    VehicleType,
)


def test_vehicle_asset_creation_and_decommission_flow() -> None:
    asset = VehicleAsset(
        vehicle_id="bike-inv-001",
        vehicle_type=VehicleType.BICYCLE,
        model="UrbanBike E3",
        purchase_date=date(2026, 9, 1),
        zone_id="zone-center",
    )

    assert asset.administrative_status == AdministrativeStatus.ACTIVE
    assert asset.update_administrative_status(AdministrativeStatus.INACTIVE) is False
    assert asset.administrative_status == AdministrativeStatus.INACTIVE

    assert asset.update_administrative_status(AdministrativeStatus.DECOMMISSIONED) is True
    assert asset.administrative_status == AdministrativeStatus.DECOMMISSIONED

    with pytest.raises(VehicleAlreadyDecommissionedError):
        asset.update_administrative_status(AdministrativeStatus.ACTIVE)


def test_vehicle_asset_validation_errors() -> None:
    with pytest.raises(InventoryDomainError, match="vehicle_id"):
        VehicleAsset(
            vehicle_id="   ",
            vehicle_type=VehicleType.BICYCLE,
            model="UrbanBike E3",
            purchase_date=date(2026, 9, 1),
            zone_id="zone-a",
        )

    with pytest.raises(InventoryDomainError, match="model"):
        VehicleAsset(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.BICYCLE,
            model="   ",
            purchase_date=date(2026, 9, 1),
            zone_id="zone-a",
        )

    with pytest.raises(InvalidZoneError):
        VehicleAsset(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.BICYCLE,
            model="UrbanBike E3",
            purchase_date=date(2026, 9, 1),
            zone_id="   ",
        )

    with pytest.raises(InventoryDomainError, match="timezone-aware"):
        VehicleAsset(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.SCOOTER,
            model="UrbanScoot S1",
            purchase_date=date(2026, 9, 1),
            zone_id="zone-a",
            created_at=datetime(2026, 9, 1, 10, 0, 0),  # noqa: DTZ001
        )
