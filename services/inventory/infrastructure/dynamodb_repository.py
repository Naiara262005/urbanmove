"""Adaptador real de InventoryRepository sobre AWS DynamoDB."""

from datetime import date, datetime
from typing import Any

from botocore.exceptions import ClientError

from services.inventory.domain.entities import VehicleAsset
from services.inventory.domain.enums import AdministrativeStatus, VehicleType
from services.inventory.domain.exceptions import VehicleAlreadyExistsError

ZONE_STATUS_INDEX_NAME = "zone-status-index"


class DynamoDBInventoryRepository:
    """Persiste y consulta activos de inventario en DynamoDB.

    Garantiza insercion atomica sin duplicados mediante
    ``ConditionExpression="attribute_not_exists(vehicle_id)"`` y emplea
    ``ExpressionAttributeNames`` en queries y filtros para evitar colisiones
    con palabras reservadas de DynamoDB.
    """

    def __init__(self, table: Any) -> None:
        self._table = table

    def create(self, asset: VehicleAsset) -> None:
        """Inserta un activo nuevo de forma atomica; lanza 409 si ya existe."""
        try:
            self._table.put_item(
                Item=self._to_item(asset),
                ConditionExpression="attribute_not_exists(vehicle_id)",
            )
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code")
            if error_code == "ConditionalCheckFailedException":
                raise VehicleAlreadyExistsError(asset.vehicle_id) from exc
            raise

    def save(self, asset: VehicleAsset) -> None:
        """Actualiza el registro completo de un activo existente."""
        self._table.put_item(Item=self._to_item(asset))

    def get_by_id(self, vehicle_id: str) -> VehicleAsset | None:
        """Recupera un activo por su clave primaria vehicle_id."""
        response = self._table.get_item(Key={"vehicle_id": vehicle_id})
        item = response.get("Item")
        if item is None:
            return None
        return self._from_item(item)

    def list_assets(
        self,
        *,
        zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        administrative_status: AdministrativeStatus | None = None,
    ) -> list[VehicleAsset]:
        """Consulta activos por GSI ``zone-status-index`` o mediante scan filtrado."""
        if zone_id is not None:
            items = self._query_by_zone(
                zone_id=zone_id,
                vehicle_type=vehicle_type,
                administrative_status=administrative_status,
            )
        else:
            items = self._scan_filtered(
                vehicle_type=vehicle_type,
                administrative_status=administrative_status,
            )
        return [self._from_item(item) for item in items]

    def _query_by_zone(
        self,
        *,
        zone_id: str,
        vehicle_type: VehicleType | None,
        administrative_status: AdministrativeStatus | None,
    ) -> list[dict[str, Any]]:
        key_conditions = ["#zone_id = :zone_id"]
        attr_names: dict[str, str] = {"#zone_id": "zone_id"}
        attr_values: dict[str, Any] = {":zone_id": zone_id}

        if administrative_status is not None:
            key_conditions.append("#administrative_status = :administrative_status")
            attr_names["#administrative_status"] = "administrative_status"
            attr_values[":administrative_status"] = administrative_status.value

        kwargs: dict[str, Any] = {
            "IndexName": ZONE_STATUS_INDEX_NAME,
            "KeyConditionExpression": " AND ".join(key_conditions),
            "ExpressionAttributeNames": attr_names,
            "ExpressionAttributeValues": attr_values,
        }

        if vehicle_type is not None:
            attr_names["#vehicle_type"] = "vehicle_type"
            attr_values[":vehicle_type"] = vehicle_type.value
            kwargs["FilterExpression"] = "#vehicle_type = :vehicle_type"

        return self._collect_paginated(self._table.query, kwargs)

    def _scan_filtered(
        self,
        *,
        vehicle_type: VehicleType | None,
        administrative_status: AdministrativeStatus | None,
    ) -> list[dict[str, Any]]:
        filters: list[str] = []
        attr_names: dict[str, str] = {}
        attr_values: dict[str, Any] = {}

        if administrative_status is not None:
            filters.append("#administrative_status = :administrative_status")
            attr_names["#administrative_status"] = "administrative_status"
            attr_values[":administrative_status"] = administrative_status.value

        if vehicle_type is not None:
            filters.append("#vehicle_type = :vehicle_type")
            attr_names["#vehicle_type"] = "vehicle_type"
            attr_values[":vehicle_type"] = vehicle_type.value

        kwargs: dict[str, Any] = {}
        if filters:
            kwargs["FilterExpression"] = " AND ".join(filters)
            kwargs["ExpressionAttributeNames"] = attr_names
            kwargs["ExpressionAttributeValues"] = attr_values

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
    def _to_item(asset: VehicleAsset) -> dict[str, Any]:
        return {
            "vehicle_id": asset.vehicle_id,
            "vehicle_type": asset.vehicle_type.value,
            "model": asset.model,
            "purchase_date": asset.purchase_date.isoformat(),
            "zone_id": asset.zone_id,
            "administrative_status": asset.administrative_status.value,
            "created_at": asset.created_at.isoformat(),
            "updated_at": asset.updated_at.isoformat(),
        }

    @staticmethod
    def _from_item(item: dict[str, Any]) -> VehicleAsset:
        return VehicleAsset(
            vehicle_id=str(item["vehicle_id"]),
            vehicle_type=VehicleType(str(item["vehicle_type"])),
            model=str(item["model"]),
            purchase_date=date.fromisoformat(str(item["purchase_date"])),
            zone_id=str(item["zone_id"]),
            administrative_status=AdministrativeStatus(str(item["administrative_status"])),
            created_at=datetime.fromisoformat(str(item["created_at"])),
            updated_at=datetime.fromisoformat(str(item["updated_at"])),
        )
