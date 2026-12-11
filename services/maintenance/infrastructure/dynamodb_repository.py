"""Adaptador real de MaintenanceRepository sobre AWS DynamoDB."""

from datetime import datetime
from typing import Any

from botocore.exceptions import ClientError

from services.maintenance.domain.entities import MaintenanceOrder
from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)
from services.maintenance.domain.exceptions import ActiveOrderAlreadyExistsError

VEHICLE_STATUS_INDEX_NAME = "vehicle-status-index"
_ORDER_ITEM_TYPE = "ORDER"
_LOCK_ITEM_TYPE = "ACTIVE_LOCK"
_LOCK_PREFIX = "ACTIVE_LOCK#"


class DynamoDBMaintenanceRepository:
    """Persiste ordenes de mantenimiento en DynamoDB con bloqueo atomico por vehiculo.

    Usa un item de bloqueo ``ACTIVE_LOCK#<vehicle_id>`` con
    ``ConditionExpression="attribute_not_exists(order_id)"`` para garantizar como
    maximo una orden activa por vehiculo, y lo libera al completar o cancelar la
    orden. Todas las consultas usan ``ExpressionAttributeNames`` (p. ej. ``#status``).
    """

    def __init__(self, table: Any) -> None:
        self._table = table

    @staticmethod
    def _lock_key(vehicle_id: str) -> str:
        return f"{_LOCK_PREFIX}{vehicle_id}"

    def create(self, order: MaintenanceOrder) -> None:
        """Adquiere el lock activo del vehiculo e inserta la orden de forma atomica."""
        lock_key = self._lock_key(order.vehicle_id)
        if order.is_active:
            try:
                self._table.put_item(
                    Item={
                        "order_id": lock_key,
                        "item_type": _LOCK_ITEM_TYPE,
                        "vehicle_id": order.vehicle_id,
                        "locked_order_id": order.order_id,
                    },
                    ConditionExpression="attribute_not_exists(order_id)",
                )
            except ClientError as exc:
                error_code = exc.response.get("Error", {}).get("Code")
                if error_code == "ConditionalCheckFailedException":
                    raise ActiveOrderAlreadyExistsError(order.vehicle_id) from exc
                raise

        try:
            self._table.put_item(
                Item=self._to_item(order),
                ConditionExpression="attribute_not_exists(order_id)",
            )
        except Exception:
            if order.is_active:
                self._table.delete_item(Key={"order_id": lock_key})
            raise

    def save(self, order: MaintenanceOrder) -> None:
        """Guarda cambios sobre la orden y libera el lock si pasa a estado terminal."""
        self._table.put_item(Item=self._to_item(order))
        if not order.is_active:
            self._table.delete_item(Key={"order_id": self._lock_key(order.vehicle_id)})

    def get_by_id(self, order_id: str) -> MaintenanceOrder | None:
        """Recupera una orden por su identificador ignorando items de bloqueo."""
        response = self._table.get_item(Key={"order_id": order_id})
        item = response.get("Item")
        if item is None or item.get("item_type") != _ORDER_ITEM_TYPE:
            return None
        return self._from_item(item)

    def list_orders(
        self,
        *,
        vehicle_id: str | None = None,
        status: MaintenanceOrderStatus | None = None,
        task_type: MaintenanceTaskType | None = None,
        assigned_technician: str | None = None,
    ) -> list[MaintenanceOrder]:
        """Consulta ordenes usando GSI ``vehicle-status-index`` o scan filtrado."""
        if vehicle_id is not None:
            items = self._query_by_vehicle(
                vehicle_id=vehicle_id,
                status=status,
                task_type=task_type,
                assigned_technician=assigned_technician,
            )
        else:
            items = self._scan_filtered(
                status=status,
                task_type=task_type,
                assigned_technician=assigned_technician,
            )
        return [
            self._from_item(item) for item in items if item.get("item_type") == _ORDER_ITEM_TYPE
        ]

    def _query_by_vehicle(
        self,
        *,
        vehicle_id: str,
        status: MaintenanceOrderStatus | None,
        task_type: MaintenanceTaskType | None,
        assigned_technician: str | None,
    ) -> list[dict[str, Any]]:
        key_conditions = ["#vehicle_id = :vehicle_id"]
        attr_names: dict[str, str] = {
            "#vehicle_id": "vehicle_id",
            "#item_type": "item_type",
        }
        attr_values: dict[str, Any] = {
            ":vehicle_id": vehicle_id,
            ":order_type": _ORDER_ITEM_TYPE,
        }

        if status is not None:
            key_conditions.append("#status = :status")
            attr_names["#status"] = "status"
            attr_values[":status"] = status.value

        filters = ["#item_type = :order_type"]
        if task_type is not None:
            filters.append("#task_type = :task_type")
            attr_names["#task_type"] = "task_type"
            attr_values[":task_type"] = task_type.value
        if assigned_technician is not None:
            filters.append("#assigned_technician = :assigned_technician")
            attr_names["#assigned_technician"] = "assigned_technician"
            attr_values[":assigned_technician"] = assigned_technician

        kwargs: dict[str, Any] = {
            "IndexName": VEHICLE_STATUS_INDEX_NAME,
            "KeyConditionExpression": " AND ".join(key_conditions),
            "FilterExpression": " AND ".join(filters),
            "ExpressionAttributeNames": attr_names,
            "ExpressionAttributeValues": attr_values,
        }
        return self._collect_paginated(self._table.query, kwargs)

    def _scan_filtered(
        self,
        *,
        status: MaintenanceOrderStatus | None,
        task_type: MaintenanceTaskType | None,
        assigned_technician: str | None,
    ) -> list[dict[str, Any]]:
        filters = ["#item_type = :order_type"]
        attr_names: dict[str, str] = {"#item_type": "item_type"}
        attr_values: dict[str, Any] = {":order_type": _ORDER_ITEM_TYPE}

        if status is not None:
            filters.append("#status = :status")
            attr_names["#status"] = "status"
            attr_values[":status"] = status.value
        if task_type is not None:
            filters.append("#task_type = :task_type")
            attr_names["#task_type"] = "task_type"
            attr_values[":task_type"] = task_type.value
        if assigned_technician is not None:
            filters.append("#assigned_technician = :assigned_technician")
            attr_names["#assigned_technician"] = "assigned_technician"
            attr_values[":assigned_technician"] = assigned_technician

        kwargs: dict[str, Any] = {
            "FilterExpression": " AND ".join(filters),
            "ExpressionAttributeNames": attr_names,
            "ExpressionAttributeValues": attr_values,
        }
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
    def _to_item(order: MaintenanceOrder) -> dict[str, Any]:
        item: dict[str, Any] = {
            "order_id": order.order_id,
            "item_type": _ORDER_ITEM_TYPE,
            "vehicle_id": order.vehicle_id,
            "task_type": order.task_type.value,
            "reason": order.reason,
            "zone_id": order.zone_id,
            "status": order.status.value,
            "created_at": order.created_at.isoformat(),
            "updated_at": order.updated_at.isoformat(),
        }
        if order.assigned_technician is not None:
            item["assigned_technician"] = order.assigned_technician
        if order.notes is not None:
            item["notes"] = order.notes
        if order.completed_at is not None:
            item["completed_at"] = order.completed_at.isoformat()
        return item

    @staticmethod
    def _from_item(item: dict[str, Any]) -> MaintenanceOrder:
        completed_raw = item.get("completed_at")
        return MaintenanceOrder(
            order_id=str(item["order_id"]),
            vehicle_id=str(item["vehicle_id"]),
            task_type=MaintenanceTaskType(str(item["task_type"])),
            reason=str(item["reason"]),
            zone_id=str(item["zone_id"]),
            status=MaintenanceOrderStatus(str(item["status"])),
            assigned_technician=(
                str(item["assigned_technician"]) if "assigned_technician" in item else None
            ),
            notes=str(item["notes"]) if "notes" in item else None,
            created_at=datetime.fromisoformat(str(item["created_at"])),
            updated_at=datetime.fromisoformat(str(item["updated_at"])),
            completed_at=(
                datetime.fromisoformat(str(completed_raw)) if completed_raw is not None else None
            ),
        )
