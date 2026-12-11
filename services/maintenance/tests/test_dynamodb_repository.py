"""Tests unitarios para DynamoDBMaintenanceRepository (lock atomico y #status)."""

from typing import Any

import pytest
from botocore.exceptions import ClientError

from services.maintenance.domain import (
    ActiveOrderAlreadyExistsError,
    MaintenanceOrder,
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)
from services.maintenance.infrastructure import (
    VEHICLE_STATUS_INDEX_NAME,
    DynamoDBMaintenanceRepository,
)


class _FakeMaintenanceTable:
    """Doble de pruebas de tabla DynamoDB con soporte de ConditionExpression y delete_item."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.last_query_kwargs: dict[str, Any] | None = None
        self.last_scan_kwargs: dict[str, Any] | None = None
        self.fail_on_order_put = False
        self.paginate_scan = False

    def put_item(
        self,
        Item: dict[str, Any],  # noqa: N803
        ConditionExpression: str | None = None,  # noqa: N803
    ) -> dict[str, Any]:
        if self.fail_on_order_put and Item.get("item_type") == "ORDER":
            raise ClientError(
                {"Error": {"Code": "InternalServerError", "Message": "forced failure"}},
                "PutItem",
            )
        order_id = Item["order_id"]
        if ConditionExpression == "attribute_not_exists(order_id)" and order_id in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "exists"}},
                "PutItem",
            )
        self.items[order_id] = dict(Item)
        return {}

    def delete_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803
        self.items.pop(Key["order_id"], None)
        return {}

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803
        item = self.items.get(Key["order_id"])
        return {"Item": dict(item)} if item is not None else {}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.last_query_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        vehicle_id = values.get(":vehicle_id")
        status_val = values.get(":status")
        order_type = values.get(":order_type")
        task_type = values.get(":task_type")
        tech = values.get(":assigned_technician")

        matched = [
            dict(item)
            for item in self.items.values()
            if item.get("vehicle_id") == vehicle_id
            and (status_val is None or item.get("status") == status_val)
            and (order_type is None or item.get("item_type") == order_type)
            and (task_type is None or item.get("task_type") == task_type)
            and (tech is None or item.get("assigned_technician") == tech)
        ]
        return {"Items": matched}

    def scan(self, **kwargs: Any) -> dict[str, Any]:
        self.last_scan_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        status_val = values.get(":status")
        order_type = values.get(":order_type")
        task_type = values.get(":task_type")
        tech = values.get(":assigned_technician")

        matched = [
            dict(item)
            for item in self.items.values()
            if (status_val is None or item.get("status") == status_val)
            and (order_type is None or item.get("item_type") == order_type)
            and (task_type is None or item.get("task_type") == task_type)
            and (tech is None or item.get("assigned_technician") == tech)
        ]
        if self.paginate_scan and len(matched) > 1:
            if "ExclusiveStartKey" not in kwargs:
                return {"Items": matched[:1], "LastEvaluatedKey": {"order_id": "page-1"}}
            return {"Items": matched[1:]}
        return {"Items": matched}


def test_atomic_active_lock_prevents_duplicates_and_releases_on_complete_and_cancel() -> None:
    table = _FakeMaintenanceTable()
    repo = DynamoDBMaintenanceRepository(table=table)

    order1 = MaintenanceOrder(
        vehicle_id="bike-lock-1",
        task_type=MaintenanceTaskType.RECHARGE,
        reason="Low battery",
        zone_id="zone-a",
    )
    repo.create(order1)
    assert "ACTIVE_LOCK#bike-lock-1" in table.items
    # get_by_id nunca devuelve el item de bloqueo
    assert repo.get_by_id("ACTIVE_LOCK#bike-lock-1") is None

    # Una segunda orden activa sobre el mismo vehiculo falla de forma atomica
    duplicate = MaintenanceOrder(
        vehicle_id="bike-lock-1",
        task_type=MaintenanceTaskType.REPAIR,
        reason="Broken bell",
        zone_id="zone-a",
    )
    with pytest.raises(ActiveOrderAlreadyExistsError):
        repo.create(duplicate)

    # Completar la orden libera el lock y permite crear otra orden
    order1.withdraw()
    order1.complete(battery_level=100)
    repo.save(order1)
    assert "ACTIVE_LOCK#bike-lock-1" not in table.items

    order2 = MaintenanceOrder(
        vehicle_id="bike-lock-1",
        task_type=MaintenanceTaskType.INSPECTION,
        reason="Routine check",
        zone_id="zone-a",
    )
    repo.create(order2)
    assert "ACTIVE_LOCK#bike-lock-1" in table.items

    # Cancelar tambien libera el lock y permite crear una tercera orden
    order2.cancel(notes="No longer needed")
    repo.save(order2)
    assert "ACTIVE_LOCK#bike-lock-1" not in table.items

    order3 = MaintenanceOrder(
        vehicle_id="bike-lock-1",
        task_type=MaintenanceTaskType.REPAIR,
        reason="Tire replacement",
        zone_id="zone-a",
    )
    repo.create(order3)
    assert repo.get_by_id(order3.order_id) is not None


def test_create_releases_lock_if_order_insert_fails() -> None:
    table = _FakeMaintenanceTable()
    table.fail_on_order_put = True
    repo = DynamoDBMaintenanceRepository(table=table)

    order = MaintenanceOrder(
        vehicle_id="scooter-err",
        task_type=MaintenanceTaskType.REPAIR,
        reason="Brake issue",
        zone_id="zone-b",
    )
    with pytest.raises(ClientError):
        repo.create(order)

    assert "ACTIVE_LOCK#scooter-err" not in table.items


def test_query_and_scan_use_gsi_expression_attribute_names_and_exclude_locks() -> None:
    table = _FakeMaintenanceTable()
    table.paginate_scan = True
    repo = DynamoDBMaintenanceRepository(table=table)

    order_a = MaintenanceOrder(
        vehicle_id="bike-q1",
        task_type=MaintenanceTaskType.RECHARGE,
        reason="Low battery",
        zone_id="zone-a",
        assigned_technician="tech-1",
    )
    order_b = MaintenanceOrder(
        vehicle_id="bike-q2",
        task_type=MaintenanceTaskType.RECHARGE,
        reason="Low battery",
        zone_id="zone-b",
        assigned_technician="tech-1",
    )
    repo.create(order_a)
    repo.create(order_b)

    by_vehicle = repo.list_orders(
        vehicle_id="bike-q1",
        status=MaintenanceOrderStatus.OPEN,
        task_type=MaintenanceTaskType.RECHARGE,
        assigned_technician="tech-1",
    )
    assert [o.order_id for o in by_vehicle] == [order_a.order_id]
    assert table.last_query_kwargs is not None
    assert table.last_query_kwargs["IndexName"] == VEHICLE_STATUS_INDEX_NAME
    assert table.last_query_kwargs["ExpressionAttributeNames"]["#status"] == "status"
    assert "#status = :status" in table.last_query_kwargs["KeyConditionExpression"]

    all_open = repo.list_orders(status=MaintenanceOrderStatus.OPEN)
    assert {o.order_id for o in all_open} == {order_a.order_id, order_b.order_id}
    assert table.last_scan_kwargs is not None
    assert table.last_scan_kwargs["ExpressionAttributeNames"]["#status"] == "status"
