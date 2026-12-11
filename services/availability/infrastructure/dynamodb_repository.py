"""Adaptador real de AvailabilityRepository sobre AWS DynamoDB."""

from datetime import datetime
from typing import Any

from services.availability.domain.entities import VehicleAvailability
from services.availability.domain.enums import VehicleState, VehicleType

ZONE_STATUS_INDEX_NAME = "zone-status-index"


class DynamoDBAvailabilityRepository:
    """Persiste y consulta el estado de disponibilidad de vehiculos en DynamoDB.

    Nota: ``status`` es una palabra reservada en DynamoDB, por lo que todas las
    consultas y filtros la referencian mediante ``ExpressionAttributeNames``
    usando el alias ``#status``.
    """

    def __init__(self, table: Any) -> None:
        self._table = table

    def save(self, vehicle: VehicleAvailability) -> None:
        """Inserta o actualiza el registro completo del vehiculo."""
        self._table.put_item(Item=self._to_item(vehicle))

    def get_by_id(self, vehicle_id: str) -> VehicleAvailability | None:
        """Recupera un vehiculo por su clave primaria vehicle_id."""
        response = self._table.get_item(Key={"vehicle_id": vehicle_id})
        item = response.get("Item")
        if item is None:
            return None
        return self._from_item(item)

    def list_vehicles(
        self,
        *,
        zone_id: str | None = None,
        status: VehicleState | None = None,
        vehicle_type: VehicleType | None = None,
    ) -> list[VehicleAvailability]:
        """Consulta vehiculos por GSI ``zone-status-index`` o mediante scan filtrado."""
        if zone_id is not None:
            items = self._query_by_zone(zone_id=zone_id, status=status, vehicle_type=vehicle_type)
        else:
            items = self._scan_filtered(status=status, vehicle_type=vehicle_type)
        return [self._from_item(item) for item in items]

    def _query_by_zone(
        self,
        *,
        zone_id: str,
        status: VehicleState | None,
        vehicle_type: VehicleType | None,
    ) -> list[dict[str, Any]]:
        key_conditions = ["zone_id = :zone_id"]
        attr_values: dict[str, Any] = {":zone_id": zone_id}
        attr_names: dict[str, str] = {}

        if status is not None:
            key_conditions.append("#status = :status")
            attr_names["#status"] = "status"
            attr_values[":status"] = status.value

        kwargs: dict[str, Any] = {
            "IndexName": ZONE_STATUS_INDEX_NAME,
            "KeyConditionExpression": " AND ".join(key_conditions),
            "ExpressionAttributeValues": attr_values,
        }
        if attr_names:
            kwargs["ExpressionAttributeNames"] = attr_names
        if vehicle_type is not None:
            kwargs["FilterExpression"] = "vehicle_type = :vehicle_type"
            attr_values[":vehicle_type"] = vehicle_type.value

        return self._collect_paginated(self._table.query, kwargs)

    def _scan_filtered(
        self,
        *,
        status: VehicleState | None,
        vehicle_type: VehicleType | None,
    ) -> list[dict[str, Any]]:
        filters: list[str] = []
        attr_values: dict[str, Any] = {}
        attr_names: dict[str, str] = {}

        if status is not None:
            filters.append("#status = :status")
            attr_names["#status"] = "status"
            attr_values[":status"] = status.value

        if vehicle_type is not None:
            filters.append("vehicle_type = :vehicle_type")
            attr_values[":vehicle_type"] = vehicle_type.value

        kwargs: dict[str, Any] = {}
        if filters:
            kwargs["FilterExpression"] = " AND ".join(filters)
            kwargs["ExpressionAttributeValues"] = attr_values
        if attr_names:
            kwargs["ExpressionAttributeNames"] = attr_names

        return self._collect_paginated(self._table.scan, kwargs)

    @staticmethod
    def _collect_paginated(operation: Any, base_kwargs: dict[str, Any]) -> list[dict[str, Any]]:
        collected: list[dict[str, Any]] = []
        kwargs = dict(base_kwargs)
        while True:
            response = operation(**kwargs)
            collected.extend(response.get("Items", []))
            last_key = response.get("LastEvaluatedKey")
            if not last_key:
                break
            kwargs["ExclusiveStartKey"] = last_key
        return collected

    @staticmethod
    def _to_item(vehicle: VehicleAvailability) -> dict[str, Any]:
        return {
            "vehicle_id": vehicle.vehicle_id,
            "vehicle_type": vehicle.vehicle_type.value,
            "zone_id": vehicle.zone_id,
            "status": vehicle.status.value,
            "battery_level": vehicle.battery_level,
            "updated_at": vehicle.updated_at.isoformat(),
        }

    @staticmethod
    def _from_item(item: dict[str, Any]) -> VehicleAvailability:
        return VehicleAvailability(
            vehicle_id=str(item["vehicle_id"]),
            vehicle_type=VehicleType(str(item["vehicle_type"])),
            zone_id=str(item["zone_id"]),
            status=VehicleState(str(item["status"])),
            battery_level=int(item["battery_level"]),
            updated_at=datetime.fromisoformat(str(item["updated_at"])),
        )
