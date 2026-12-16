"""Adaptador real de RelocationRepository sobre AWS DynamoDB."""

from datetime import datetime
from typing import Any

from botocore.exceptions import ClientError

from services.relocation.domain.entities import RelocationOrder
from services.relocation.domain.enums import RelocationOrderStatus, VehicleType
from services.relocation.domain.exceptions import DuplicateOrderError

STATUS_CREATED_INDEX_NAME = "status-created-index"


class DynamoDBRelocationRepository:
    """Persiste y consulta ordenes de recolocacion en DynamoDB.

    Usa ``ConditionExpression="attribute_not_exists(order_id)"`` en inserciones
    y ``ExpressionAttributeNames`` (``#status``, etc.) en queries y scans.
    """

    def __init__(self, table: Any) -> None:
        self._table = table

    def create(self, order: RelocationOrder) -> None:
        """Inserta una nueva orden de forma atomica; falla si order_id ya existe."""
        try:
            self._table.put_item(
                Item=self._to_item(order),
                ConditionExpression="attribute_not_exists(order_id)",
            )
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code")
            if error_code == "ConditionalCheckFailedException":
                raise DuplicateOrderError(order.order_id) from exc
            raise

    def save(self, order: RelocationOrder) -> None:
        """Actualiza el registro completo de una orden de recolocacion."""
        self._table.put_item(Item=self._to_item(order))

    def get_by_id(self, order_id: str) -> RelocationOrder | None:
        """Recupera una orden por su clave primaria order_id."""
        response = self._table.get_item(Key={"order_id": order_id})
        item = response.get("Item")
        if item is None:
            return None
        return self._from_item(item)

    def list_orders(
        self,
        *,
        status: RelocationOrderStatus | None = None,
        source_zone_id: str | None = None,
        target_zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        assigned_operator: str | None = None,
    ) -> list[RelocationOrder]:
        """Consulta ordenes por GSI ``status-created-index`` o mediante scan filtrado."""
        if status is not None:
            items = self._query_by_status(
                status=status,
                source_zone_id=source_zone_id,
                target_zone_id=target_zone_id,
                vehicle_type=vehicle_type,
                assigned_operator=assigned_operator,
            )
        else:
            items = self._scan_filtered(
                source_zone_id=source_zone_id,
                target_zone_id=target_zone_id,
                vehicle_type=vehicle_type,
                assigned_operator=assigned_operator,
            )
        return [self._from_item(item) for item in items]

    def _query_by_status(
        self,
        *,
        status: RelocationOrderStatus,
        source_zone_id: str | None,
        target_zone_id: str | None,
        vehicle_type: VehicleType | None,
        assigned_operator: str | None,
    ) -> list[dict[str, Any]]:
        attr_names: dict[str, str] = {"#status": "status"}
        attr_values: dict[str, Any] = {":status": status.value}
        filters = self._build_filters(
            attr_names=attr_names,
            attr_values=attr_values,
            source_zone_id=source_zone_id,
            target_zone_id=target_zone_id,
            vehicle_type=vehicle_type,
            assigned_operator=assigned_operator,
        )

        kwargs: dict[str, Any] = {
            "IndexName": STATUS_CREATED_INDEX_NAME,
            "KeyConditionExpression": "#status = :status",
            "ExpressionAttributeNames": attr_names,
            "ExpressionAttributeValues": attr_values,
        }
        if filters:
            kwargs["FilterExpression"] = " AND ".join(filters)

        return self._collect_paginated(self._table.query, kwargs)

    def _scan_filtered(
        self,
        *,
        source_zone_id: str | None,
        target_zone_id: str | None,
        vehicle_type: VehicleType | None,
        assigned_operator: str | None,
    ) -> list[dict[str, Any]]:
        attr_names: dict[str, str] = {}
        attr_values: dict[str, Any] = {}
        filters = self._build_filters(
            attr_names=attr_names,
            attr_values=attr_values,
            source_zone_id=source_zone_id,
            target_zone_id=target_zone_id,
            vehicle_type=vehicle_type,
            assigned_operator=assigned_operator,
        )

        kwargs: dict[str, Any] = {}
        if filters:
            kwargs["FilterExpression"] = " AND ".join(filters)
            kwargs["ExpressionAttributeNames"] = attr_names
            kwargs["ExpressionAttributeValues"] = attr_values

        return self._collect_paginated(self._table.scan, kwargs)

    @staticmethod
    def _build_filters(
        *,
        attr_names: dict[str, str],
        attr_values: dict[str, Any],
        source_zone_id: str | None,
        target_zone_id: str | None,
        vehicle_type: VehicleType | None,
        assigned_operator: str | None,
    ) -> list[str]:
        filters: list[str] = []
        if source_zone_id is not None:
            filters.append("#source_zone_id = :source_zone_id")
            attr_names["#source_zone_id"] = "source_zone_id"
            attr_values[":source_zone_id"] = source_zone_id
        if target_zone_id is not None:
            filters.append("#target_zone_id = :target_zone_id")
            attr_names["#target_zone_id"] = "target_zone_id"
            attr_values[":target_zone_id"] = target_zone_id
        if vehicle_type is not None:
            filters.append("#vehicle_type = :vehicle_type")
            attr_names["#vehicle_type"] = "vehicle_type"
            attr_values[":vehicle_type"] = vehicle_type.value
        if assigned_operator is not None:
            filters.append("#assigned_operator = :assigned_operator")
            attr_names["#assigned_operator"] = "assigned_operator"
            attr_values[":assigned_operator"] = assigned_operator
        return filters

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
    def _to_item(order: RelocationOrder) -> dict[str, Any]:
        item: dict[str, Any] = {
            "order_id": order.order_id,
            "source_zone_id": order.source_zone_id,
            "target_zone_id": order.target_zone_id,
            "vehicle_type": order.vehicle_type.value,
            "quantity": order.quantity,
            "reason": order.reason,
            "priority": order.priority,
            "status": order.status.value,
            "created_at": order.created_at.isoformat(),
            "updated_at": order.updated_at.isoformat(),
        }
        if order.assigned_operator is not None:
            item["assigned_operator"] = order.assigned_operator
        if order.notes is not None:
            item["notes"] = order.notes
        if order.completed_at is not None:
            item["completed_at"] = order.completed_at.isoformat()
        return item

    @staticmethod
    def _from_item(item: dict[str, Any]) -> RelocationOrder:
        completed_raw = item.get("completed_at")
        return RelocationOrder(
            order_id=str(item["order_id"]),
            source_zone_id=str(item["source_zone_id"]),
            target_zone_id=str(item["target_zone_id"]),
            vehicle_type=VehicleType(str(item["vehicle_type"])),
            quantity=int(item["quantity"]),
            reason=str(item["reason"]),
            priority=int(item["priority"]),
            status=RelocationOrderStatus(str(item["status"])),
            assigned_operator=(
                str(item["assigned_operator"]) if "assigned_operator" in item else None
            ),
            notes=str(item["notes"]) if "notes" in item else None,
            created_at=datetime.fromisoformat(str(item["created_at"])),
            updated_at=datetime.fromisoformat(str(item["updated_at"])),
            completed_at=(
                datetime.fromisoformat(str(completed_raw)) if completed_raw is not None else None
            ),
        )
