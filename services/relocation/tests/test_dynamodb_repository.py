"""Tests unitarios para DynamoDBRelocationRepository."""

from decimal import Decimal
from typing import Any

import pytest
from botocore.exceptions import ClientError

from services.relocation.domain import (
    DuplicateOrderError,
    RelocationOrder,
    RelocationOrderStatus,
    VehicleType,
)
from services.relocation.infrastructure import (
    STATUS_CREATED_INDEX_NAME,
    DynamoDBRelocationRepository,
)


class _FakeRelocationTable:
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
        order_id = Item["order_id"]
        if ConditionExpression == "attribute_not_exists(order_id)" and order_id in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "exists"}},
                "PutItem",
            )
        stored = dict(Item)
        stored["quantity"] = Decimal(str(stored["quantity"]))
        stored["priority"] = Decimal(str(stored["priority"]))
        self.items[order_id] = stored
        return {}

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803
        item = self.items.get(Key["order_id"])
        return {"Item": dict(item)} if item is not None else {}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.last_query_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        status_val = values.get(":status")
        source = values.get(":source_zone_id")
        target = values.get(":target_zone_id")
        vtype = values.get(":vehicle_type")
        op = values.get(":assigned_operator")

        matched = [
            dict(item)
            for item in self.items.values()
            if item.get("status") == status_val
            and (source is None or item.get("source_zone_id") == source)
            and (target is None or item.get("target_zone_id") == target)
            and (vtype is None or item.get("vehicle_type") == vtype)
            and (op is None or item.get("assigned_operator") == op)
        ]
        return {"Items": matched}

    def scan(self, **kwargs: Any) -> dict[str, Any]:
        self.last_scan_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        source = values.get(":source_zone_id")
        target = values.get(":target_zone_id")
        vtype = values.get(":vehicle_type")
        op = values.get(":assigned_operator")

        matched = [
            dict(item)
            for item in self.items.values()
            if (source is None or item.get("source_zone_id") == source)
            and (target is None or item.get("target_zone_id") == target)
            and (vtype is None or item.get("vehicle_type") == vtype)
            and (op is None or item.get("assigned_operator") == op)
        ]
        if self.paginate_scan and len(matched) > 1:
            if "ExclusiveStartKey" not in kwargs:
                return {"Items": matched[:1], "LastEvaluatedKey": {"order_id": "page-1"}}
            return {"Items": matched[1:]}
        return {"Items": matched}


def test_create_uses_condition_expression_and_roundtrips_order() -> None:
    table = _FakeRelocationTable()
    repo = DynamoDBRelocationRepository(table=table)
    order = RelocationOrder(
        order_id="rel-db-1",
        source_zone_id="zone-north",
        target_zone_id="zone-center",
        vehicle_type=VehicleType.BICYCLE,
        quantity=5,
        reason="Deficit in center",
        priority=1,
    )

    repo.create(order)
    assert table.last_condition_expression == "attribute_not_exists(order_id)"

    loaded = repo.get_by_id("rel-db-1")
    assert loaded is not None
    assert loaded.quantity == 5
    assert isinstance(loaded.quantity, int)
    assert loaded.priority == 1
    assert repo.get_by_id("missing") is None

    with pytest.raises(DuplicateOrderError):
        repo.create(order)

    table.raise_unexpected_error = True
    with pytest.raises(ClientError):
        repo.create(order)


def test_query_by_status_uses_gsi_and_expression_attribute_names() -> None:
    table = _FakeRelocationTable()
    table.paginate_scan = True
    repo = DynamoDBRelocationRepository(table=table)

    order1 = RelocationOrder(
        order_id="rel-1",
        source_zone_id="zone-north",
        target_zone_id="zone-center",
        vehicle_type=VehicleType.SCOOTER,
        quantity=3,
        reason="Peak demand",
        assigned_operator="op-1",
    )
    order2 = RelocationOrder(
        order_id="rel-2",
        source_zone_id="zone-port",
        target_zone_id="zone-beach",
        vehicle_type=VehicleType.SCOOTER,
        quantity=2,
        reason="Weekend peak",
    )
    repo.create(order1)
    repo.create(order2)

    pending_scooters = repo.list_orders(
        status=RelocationOrderStatus.PENDING,
        source_zone_id="zone-north",
        target_zone_id="zone-center",
        vehicle_type=VehicleType.SCOOTER,
        assigned_operator="op-1",
    )
    assert [o.order_id for o in pending_scooters] == ["rel-1"]
    assert table.last_query_kwargs is not None
    assert table.last_query_kwargs["IndexName"] == STATUS_CREATED_INDEX_NAME
    assert table.last_query_kwargs["ExpressionAttributeNames"]["#status"] == "status"
    assert table.last_query_kwargs["KeyConditionExpression"] == "#status = :status"

    all_scooters = repo.list_orders(vehicle_type=VehicleType.SCOOTER)
    assert {o.order_id for o in all_scooters} == {"rel-1", "rel-2"}
    assert table.last_scan_kwargs is not None
    assert "#vehicle_type" in table.last_scan_kwargs["ExpressionAttributeNames"]
