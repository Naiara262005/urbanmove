"""Tests unitarios para DynamoDBProcessedEventsStore."""

from typing import Any
from uuid import uuid4

import pytest
from botocore.exceptions import ClientError

from shared.idempotency import DynamoDBProcessedEventsStore


class _FakeDynamoDBTable:
    """Doble de pruebas minimalista que simula get_item y put_item condicional."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.last_condition_expression: str | None = None
        self.raise_unexpected_error = False

    def get_item(self, Key: dict[str, str]) -> dict[str, Any]:  # noqa: N803
        item = self.items.get(Key["event_id"])
        if item is None:
            return {}
        return {"Item": dict(item)}

    def put_item(
        self,
        Item: dict[str, Any],  # noqa: N803
        ConditionExpression: str | None = None,  # noqa: N803
    ) -> dict[str, Any]:
        if self.raise_unexpected_error:
            raise ClientError(
                {"Error": {"Code": "ProvisionedThroughputExceededException", "Message": "busy"}},
                "PutItem",
            )
        self.last_condition_expression = ConditionExpression
        event_id = Item["event_id"]
        if ConditionExpression == "attribute_not_exists(event_id)" and event_id in self.items:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "exists"}},
                "PutItem",
            )
        self.items[event_id] = dict(Item)
        return {}


def test_mark_as_processed_stores_item_with_ttl_and_rejects_duplicates() -> None:
    table = _FakeDynamoDBTable()
    store = DynamoDBProcessedEventsStore(table=table, ttl_seconds=3600)
    event_id = uuid4()

    assert store.has_been_processed(event_id) is False
    assert store.mark_as_processed(event_id) is True
    assert store.has_been_processed(event_id) is True
    assert store.mark_as_processed(event_id) is False
    assert table.last_condition_expression == "attribute_not_exists(event_id)"

    stored = table.items[str(event_id)]
    assert stored["event_id"] == str(event_id)
    assert isinstance(stored["expires_at"], int)
    assert "processed_at" in stored


def test_mark_as_processed_reraises_unexpected_client_error() -> None:
    table = _FakeDynamoDBTable()
    table.raise_unexpected_error = True
    store = DynamoDBProcessedEventsStore(table=table)

    with pytest.raises(ClientError):
        store.mark_as_processed(uuid4())


def test_invalid_ttl_raises_value_error() -> None:
    table = _FakeDynamoDBTable()
    with pytest.raises(ValueError, match="ttl_seconds"):
        DynamoDBProcessedEventsStore(table=table, ttl_seconds=0)
