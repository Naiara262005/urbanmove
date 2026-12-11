"""Tests unitarios para DynamoDBAvailabilityRepository."""

from decimal import Decimal
from typing import Any

from services.availability.domain import VehicleAvailability, VehicleState, VehicleType
from services.availability.infrastructure import (
    ZONE_STATUS_INDEX_NAME,
    DynamoDBAvailabilityRepository,
)


class _FakeAvailabilityTable:
    """Doble de pruebas de tabla DynamoDB que registra los parametros de query/scan."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.last_query_kwargs: dict[str, Any] | None = None
        self.last_scan_kwargs: dict[str, Any] | None = None
        self.paginate_scan = False
        self._scan_calls = 0

    def put_item(self, Item: dict[str, Any]) -> dict[str, Any]:  # noqa: N803
        stored = dict(Item)
        # Simula el tipo Decimal que devuelve boto3 DynamoDB para numeros
        stored["battery_level"] = Decimal(str(stored["battery_level"]))
        self.items[stored["vehicle_id"]] = stored
        return {}

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803
        item = self.items.get(Key["vehicle_id"])
        return {"Item": dict(item)} if item is not None else {}

    def query(self, **kwargs: Any) -> dict[str, Any]:
        self.last_query_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        zone_id = values.get(":zone_id")
        status_val = values.get(":status")
        vehicle_type = values.get(":vehicle_type")

        matched = [
            dict(item)
            for item in self.items.values()
            if item["zone_id"] == zone_id
            and (status_val is None or item["status"] == status_val)
            and (vehicle_type is None or item["vehicle_type"] == vehicle_type)
        ]
        return {"Items": matched}

    def scan(self, **kwargs: Any) -> dict[str, Any]:
        self.last_scan_kwargs = kwargs
        values = kwargs.get("ExpressionAttributeValues", {})
        status_val = values.get(":status")
        vehicle_type = values.get(":vehicle_type")

        matched = [
            dict(item)
            for item in self.items.values()
            if (status_val is None or item["status"] == status_val)
            and (vehicle_type is None or item["vehicle_type"] == vehicle_type)
        ]

        if self.paginate_scan and len(matched) > 1:
            self._scan_calls += 1
            if "ExclusiveStartKey" not in kwargs:
                return {"Items": matched[:1], "LastEvaluatedKey": {"vehicle_id": "page-1"}}
            return {"Items": matched[1:]}
        return {"Items": matched}


def test_save_and_get_by_id_roundtrip() -> None:
    table = _FakeAvailabilityTable()
    repo = DynamoDBAvailabilityRepository(table=table)
    vehicle = VehicleAvailability(
        vehicle_id="bike-db-1",
        vehicle_type=VehicleType.BICYCLE,
        zone_id="zone-center",
        battery_level=88,
    )

    repo.save(vehicle)
    loaded = repo.get_by_id("bike-db-1")

    assert loaded is not None
    assert loaded.vehicle_id == "bike-db-1"
    assert loaded.vehicle_type == VehicleType.BICYCLE
    assert loaded.zone_id == "zone-center"
    assert loaded.status == VehicleState.AVAILABLE
    assert loaded.battery_level == 88
    assert isinstance(loaded.battery_level, int)
    assert repo.get_by_id("missing") is None


def test_query_by_zone_uses_gsi_and_expression_attribute_names_for_status() -> None:
    table = _FakeAvailabilityTable()
    repo = DynamoDBAvailabilityRepository(table=table)
    repo.save(
        VehicleAvailability(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.BICYCLE,
            zone_id="zone-center",
            status=VehicleState.AVAILABLE,
        )
    )
    repo.save(
        VehicleAvailability(
            vehicle_id="scooter-1",
            vehicle_type=VehicleType.SCOOTER,
            zone_id="zone-center",
            status=VehicleState.AVAILABLE,
        )
    )
    repo.save(
        VehicleAvailability(
            vehicle_id="bike-2",
            vehicle_type=VehicleType.BICYCLE,
            zone_id="zone-center",
            status=VehicleState.CHARGING,
        )
    )

    results = repo.list_vehicles(
        zone_id="zone-center",
        status=VehicleState.AVAILABLE,
        vehicle_type=VehicleType.SCOOTER,
    )

    assert [v.vehicle_id for v in results] == ["scooter-1"]
    assert table.last_query_kwargs is not None
    assert table.last_query_kwargs["IndexName"] == ZONE_STATUS_INDEX_NAME
    assert table.last_query_kwargs["ExpressionAttributeNames"] == {"#status": "status"}
    assert "#status = :status" in table.last_query_kwargs["KeyConditionExpression"]
    assert table.last_query_kwargs["FilterExpression"] == "vehicle_type = :vehicle_type"


def test_scan_uses_expression_attribute_names_for_status_and_handles_pagination() -> None:
    table = _FakeAvailabilityTable()
    table.paginate_scan = True
    repo = DynamoDBAvailabilityRepository(table=table)
    repo.save(
        VehicleAvailability(
            vehicle_id="bike-1",
            vehicle_type=VehicleType.BICYCLE,
            zone_id="zone-a",
            status=VehicleState.LOW_BATTERY,
            battery_level=12,
        )
    )
    repo.save(
        VehicleAvailability(
            vehicle_id="bike-2",
            vehicle_type=VehicleType.BICYCLE,
            zone_id="zone-b",
            status=VehicleState.LOW_BATTERY,
            battery_level=15,
        )
    )

    results = repo.list_vehicles(status=VehicleState.LOW_BATTERY)

    assert {v.vehicle_id for v in results} == {"bike-1", "bike-2"}
    assert table.last_scan_kwargs is not None
    assert table.last_scan_kwargs["ExpressionAttributeNames"] == {"#status": "status"}
    assert "#status = :status" in table.last_scan_kwargs["FilterExpression"]
