"""Adaptador DynamoDB para control de idempotencia por event_id."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from botocore.exceptions import ClientError

_DEFAULT_TTL_SECONDS = 7 * 24 * 60 * 60  # 7 dias


class DynamoDBProcessedEventsStore:
    """Adaptador real de ProcessedEventsStore sobre una tabla DynamoDB.

    Utiliza ``ConditionExpression="attribute_not_exists(event_id)"`` para
    garantizar atomicidad ante entregas duplicadas y un atributo TTL
    ``expires_at`` compatible con ``urbanmove-processed-events-<env>``.
    """

    def __init__(self, table: Any, ttl_seconds: int = _DEFAULT_TTL_SECONDS) -> None:
        if ttl_seconds <= 0:
            msg = "ttl_seconds must be a positive integer"
            raise ValueError(msg)
        self._table = table
        self._ttl_seconds = ttl_seconds

    def has_been_processed(self, event_id: UUID) -> bool:
        """Consulta en DynamoDB si el event_id ya figura como procesado."""
        response = self._table.get_item(Key={"event_id": str(event_id)})
        return "Item" in response

    def mark_as_processed(self, event_id: UUID) -> bool:
        """Registra el event_id de forma atomica; devuelve False si ya existia."""
        now = datetime.now(UTC)
        expires_at = int(now.timestamp()) + self._ttl_seconds
        try:
            self._table.put_item(
                Item={
                    "event_id": str(event_id),
                    "processed_at": now.isoformat(),
                    "expires_at": expires_at,
                },
                ConditionExpression="attribute_not_exists(event_id)",
            )
        except ClientError as exc:
            error_code = exc.response.get("Error", {}).get("Code")
            if error_code == "ConditionalCheckFailedException":
                return False
            raise
        return True
