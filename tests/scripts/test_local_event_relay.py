"""Tests unitarios de scripts/local_event_relay.py."""

import json
from typing import Any

import httpx

from scripts.local_event_relay import (
    RelayRoute,
    build_default_routes,
    relay_route_once,
)
from shared.events import EventFactory, EventType


class _FakeSQSClient:
    """Doble de pruebas de cliente SQS que registra mensajes borrados."""

    def __init__(self, messages: list[dict[str, Any]]) -> None:
        self._messages = list(messages)
        self.deleted_handles: list[str] = []

    def receive_message(self, **_kwargs: Any) -> dict[str, Any]:
        batch = list(self._messages)
        self._messages.clear()
        return {"Messages": batch}

    def delete_message(self, *, QueueUrl: str, ReceiptHandle: str) -> dict[str, Any]:  # noqa: N803
        assert QueueUrl
        self.deleted_handles.append(ReceiptHandle)
        return {}


def test_relay_forwards_raw_and_sns_envelope_and_deletes_only_on_2xx() -> None:
    factory = EventFactory(source="inventory")
    raw_event = factory.create(
        EventType.VEHICLE_PURCHASED,
        payload={"vehicle_id": "bike-1", "zone_id": "zone-a", "vehicle_type": "BICYCLE"},
        correlation_id="corr-relay-1",
    )
    sns_event = factory.create(
        EventType.DEMAND_HOTSPOT_DETECTED,
        payload={"source_zone_id": "zone-a", "target_zone_id": "zone-b", "quantity": 3},
        correlation_id="corr-relay-2",
    )

    sqs = _FakeSQSClient(
        [
            {"ReceiptHandle": "rh-1", "Body": raw_event.to_json()},
            {"ReceiptHandle": "rh-2", "Body": json.dumps({"Message": sns_event.to_json()})},
            {"ReceiptHandle": "rh-bad-json", "Body": "not-json"},
        ]
    )

    seen_headers: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("X-Correlation-ID", ""))
        return httpx.Response(200, json={"processed": True})

    route = RelayRoute(
        queue_name="urbanmove-availability-sync-dev",
        target_url="http://availability.local/events",
    )
    with httpx.Client(transport=httpx.MockTransport(_handler)) as http_client:
        stats = relay_route_once(
            sqs_client=sqs,
            http_client=http_client,
            route=route,
            queue_url="http://localstack/queue",
        )

    assert stats.forwarded == 2
    assert stats.failed == 1
    assert sqs.deleted_handles == ["rh-1", "rh-2"]
    assert seen_headers == ["corr-relay-1", "corr-relay-2"]


def test_relay_keeps_message_in_queue_on_5xx_or_transport_error() -> None:
    factory = EventFactory(source="analytics")
    event_500 = factory.create(EventType.DEMAND_HOTSPOT_DETECTED, payload={})
    event_err = factory.create(EventType.DEMAND_HOTSPOT_DETECTED, payload={})

    sqs = _FakeSQSClient(
        [
            {"ReceiptHandle": "rh-500", "Body": event_500.to_json()},
            {"ReceiptHandle": "rh-err", "Body": event_err.to_json()},
        ]
    )
    call_count = 0

    def _failing_handler(_request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return httpx.Response(503, text="Unavailable")
        msg = "connection refused"
        raise httpx.ConnectError(msg)

    route = RelayRoute(
        queue_name="urbanmove-relocation-sync-dev",
        target_url="http://relocation.local/events",
    )
    with httpx.Client(transport=httpx.MockTransport(_failing_handler)) as http_client:
        stats = relay_route_once(
            sqs_client=sqs,
            http_client=http_client,
            route=route,
            queue_url="http://localstack/queue",
        )

    assert stats.forwarded == 0
    assert stats.failed == 2
    assert sqs.deleted_handles == []


def test_build_default_routes_uses_dev_queue_names() -> None:
    routes = build_default_routes(environment="dev")
    assert [r.queue_name for r in routes] == [
        "urbanmove-availability-sync-dev",
        "urbanmove-relocation-sync-dev",
    ]
    assert all(r.target_url.endswith("/events") for r in routes)
