"""Tests unitarios para DynamoDBInventoryRepository."""

from datetime import date
from typing import Any

import pytest
from botocore.exceptions import ClientError

from services.inventory.domain import (
    AdministrativeStatus,
    VehicleAlreadyExistsError,
    VehicleAsset,
    VehicleType,
)
from services.inventory.infrastructure import (
    ZONE_STATUS_INDEX_NAME,
    DynamoDBInventoryRepository,
)


class _FakeInventoryTable:
    """Doble de pruebas de tabla DynamoDB que valida ConditionExpression y queries."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.last_condition_expression: str | None = None
        self.last_query_kwargs: dict[str, Any] | None = None
        self.last_scan_kwargs: dict[str, Any] | None = None
        self.raise_unexpected_error = False
        self.paginate_scan = False

    def put_item(
        self,
        Item: dict[str, Any],  # noqa: N803
        ConditionExpression: str | None = None,  # noqa: N803
    ) -> dict[str, Any]:
        if self.raise_unexpected_error:
            raise ClientError(
                {"Error": {"Code": "InternalServerError", "Message": "boom"}},
                "PutItem",
            )
        self.last_condition_expression = ConditionExpression
        vehicle_id = Item["vehicle_id"]
        if ConditionExpression == "attribute_not_exists(vehicle_id)" and vehicle_id in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "exists"}},
                "PutItem",
            )
        self.items[vehicle_id] = dict(Item)
        return {}

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803
        item = self.items.get(Key["vehicle_id"])
        return {"Item": dict(item)} if item is not None else {}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.last_query_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        zone_id = values.get(":zone_id")
        admin_status = values.get(":administrative_status")
        vehicle_type = values.get(":vehicle_type")

        matched = [
            dict(item)
            for item in self.items.values()
            if item["zone_id"] == zone_id
            and (admin_status is None or item["administrative_status"] == admin_status)
            and (vehicle_type is None or item["vehicle_type"] == vehicle_type)
        ]
        return {"Items": matched}

    def scan(self, **kwargs: Any) -> dict[str, Any]:
        self.last_scan_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        admin_status = values.get(":administrative_status")
        vehicle_type = values.get(":vehicle_type")

        matched = [
            dict(item)
            for item in self.items.values()
            if (admin_status is None or item["administrative_status"] == admin_status)
            and (vehicle_type is None or item["vehicle_type"] == vehicle_type)
        ]
        if self.paginate_scan and len(matched) > 1:
            if "ExclusiveStartKey" not in kwargs:
                return {"Items": matched[:1], "LastEvaluatedKey": {"vehicle_id": "page-1"}}
            return {"Items": matched[1:]}
        return {"Items": matched}


def test_create_uses_condition_expression_and_rejects_duplicates() -> None:
    table = _FakeInventoryTable()
    repo = DynamoDBInventoryRepository(table=table)
    asset = VehicleAsset(
        vehicle_id="bike-db-1",
        vehicle_type=VehicleType.BICYCLE,
        model="UrbanBike M1",
        purchase_date=date(2026, 9, 10),
        zone_id="zone-center",
    )

    repo.create(asset)
    assert table.last_condition_expression == "attribute_not_exists(vehicle_id)"

    loaded = repo.get_by_id("bike-db-1")
    assert loaded is not None
    assert loaded.model == "UrbanBike M1"
    assert loaded.purchase_date == date(2026, 9, 10)
    assert repo.get_by_id("unknown") is None

    with pytest.raises(VehicleAlreadyExistsError):
        repo.create(asset)

    table.raise_unexpected_error = True
    with pytest.raises(ClientError):
        repo.create(asset)


def test_query_and_scan_use_gsi_and_expression_attribute_names() -> None:
    table = _FakeInventoryTable()
    table.paginate_scan = True
    repo = DynamoDBInventoryRepository(table=table)
    repo.create(
        VehicleAsset(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.BICYCLE,
            model="UrbanBike M1",
            purchase_date=date(2026, 9, 10),
            zone_id="zone-center",
        )
    )
    repo.create(
        VehicleAsset(
            vehicle_id="scooter-1",
            vehicle_type=VehicleType.SCOOTER,
            model="UrbanScoot S1",
            purchase_date=date(2026, 9, 11),
            zone_id="zone-center",
        )
    )

    by_zone = repo.list_assets(
        zone_id="zone-center",
        administrative_status=AdministrativeStatus.ACTIVE,
        vehicle_type=VehicleType.SCOOTER,
    )
    assert [a.vehicle_id for a in by_zone] == ["scooter-1"]
    assert table.last_query_kwargs is not None
    assert table.last_query_kwargs["IndexName"] == ZONE_STATUS_INDEX_NAME
    assert "#administrative_status" in table.last_query_kwargs["ExpressionAttributeNames"]
    assert "#vehicle_type" in table.last_query_kwargs["ExpressionAttributeNames"]

    all_active = repo.list_assets(administrative_status=AdministrativeStatus.ACTIVE)
    assert {a.vehicle_id for a in all_active} == {"bike-1", "scooter-1"}
    assert table.last_scan_kwargs is not None
    assert "#administrative_status" in table.last_scan_kwargs["ExpressionAttributeNames"]
