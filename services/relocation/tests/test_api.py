"""Tests unitarios de la capa API FastAPI de relocation."""

from fastapi.testclient import TestClient

from services.relocation.api.main import create_app
from services.relocation.api.middleware import CORRELATION_ID_HEADER
from services.relocation.infrastructure import (
    InMemoryRelocationRepository,
    RelocationSettings,
)
from shared.events import EventFactory, EventType, InMemoryEventPublisher
from shared.idempotency import InMemoryProcessedEventsStore


def _build_test_client() -> tuple[TestClient, InMemoryEventPublisher]:
    repo = InMemoryRelocationRepository()
    publisher = InMemoryEventPublisher()
    store = InMemoryProcessedEventsStore()
    settings = RelocationSettings(
        urbanmove_environment="test",
        urbanmove_service_name="relocation",
    )
    app = create_app(
        settings=settings,
        repository=repo,
        event_publisher=publisher,
        processed_events_store=store,
    )
    return TestClient(app), publisher


def test_health_endpoint_and_correlation_id() -> None:
    client, _ = _build_test_client()

    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "relocation"}
    assert CORRELATION_ID_HEADER in resp.headers

    traced = client.get("/health", headers={CORRELATION_ID_HEADER: "trace-rel-77"})
    assert traced.headers[CORRELATION_ID_HEADER] == "trace-rel-77"


def test_relocation_order_api_workflow_and_validation() -> None:
    client, publisher = _build_test_client()

    # Misma zona origen y destino -> 422
    invalid_resp = client.post(
        "/orders",
        json={
            "source_zone_id": "zone-center",
            "target_zone_id": "zone-center",
            "vehicle_type": "BICYCLE",
            "quantity": 3,
            "reason": "Invalid route",
        },
    )
    assert invalid_resp.status_code == 422

    # Creacion manual -> 201 + RelocationOrderCreated
    create_resp = client.post(
        "/orders",
        json={
            "source_zone_id": "zone-north",
            "target_zone_id": "zone-center",
            "vehicle_type": "BICYCLE",
            "quantity": 4,
            "reason": "Morning rush",
        },
        headers={CORRELATION_ID_HEADER: "corr-rel-1"},
    )
    assert create_resp.status_code == 201
    order_id = create_resp.json()["order_id"]
    assert create_resp.json()["status"] == "PENDING"
    assert publisher.by_type(EventType.RELOCATION_ORDER_CREATED)[0].correlation_id == "corr-rel-1"

    # Listado y consulta (200 / 404)
    assert len(client.get("/orders", params={"status": "PENDING"}).json()) == 1
    assert client.get(f"/orders/{order_id}").status_code == 200
    assert client.get("/orders/missing-id").status_code == 404

    # Completar sin iniciar -> 409
    assert client.post(f"/orders/{order_id}/complete").status_code == 409

    # Asignar -> Iniciar -> Completar -> RelocationOrderCompleted
    assert (
        client.patch(
            f"/orders/{order_id}/assign",
            json={"operator_id": "op-carla"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/orders/{order_id}/start",
            json={"notes": "Departing depot"},
        ).status_code
        == 200
    )
    complete_resp = client.post(
        f"/orders/{order_id}/complete",
        json={"notes": "All bikes parked"},
        headers={CORRELATION_ID_HEADER: "corr-rel-2"},
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["status"] == "COMPLETED"
    completed_events = publisher.by_type(EventType.RELOCATION_ORDER_COMPLETED)
    assert len(completed_events) == 1
    assert completed_events[0].correlation_id == "corr-rel-2"


def test_plan_endpoint_and_idempotent_hotspot_events_endpoint() -> None:
    client, publisher = _build_test_client()

    # Planificacion via Strategy Pattern
    plan_resp = client.post(
        "/orders/plan",
        json={
            "vehicle_type": "SCOOTER",
            "strategy": "THRESHOLD_DEMAND",
            "zones": [
                {"zone_id": "zone-center", "available_vehicles": 1, "recent_demand": 15},
                {"zone_id": "zone-north", "available_vehicles": 9, "recent_demand": 2},
            ],
        },
    )
    assert plan_resp.status_code == 201
    planned_orders = plan_resp.json()
    assert len(planned_orders) == 1
    assert planned_orders[0]["source_zone_id"] == "zone-north"
    assert planned_orders[0]["target_zone_id"] == "zone-center"

    # Cancelacion de la orden planificada
    cancel_resp = client.post(
        f"/orders/{planned_orders[0]['order_id']}/cancel",
        json={"notes": "Handled by another van"},
    )
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"

    # POST /events con DemandHotspotDetected + dedupe por event_id (200 OK sin duplicar)
    factory = EventFactory(source="lambda_datamarts_and_relocation")
    hotspot = factory.create(
        EventType.DEMAND_HOTSPOT_DETECTED,
        payload={
            "zones": [
                {"zone_id": "zone-beach", "available_vehicles": 2, "recent_demand": 14},
                {"zone_id": "zone-port", "available_vehicles": 10, "recent_demand": 1},
            ],
            "vehicle_type": "BICYCLE",
        },
        correlation_id="corr-evt-hotspot",
    )

    first = client.post(
        "/events", content=hotspot.to_json(), headers={"Content-Type": "application/json"}
    )
    assert first.status_code == 200
    assert first.json()["processed"] is True
    assert first.json()["duplicate"] is False
    assert len(first.json()["created_order_ids"]) == 1

    second = client.post(
        "/events", content=hotspot.to_json(), headers={"Content-Type": "application/json"}
    )
    assert second.status_code == 200
    assert second.json()["processed"] is False
    assert second.json()["duplicate"] is True
    assert second.json()["created_order_ids"] == []

    # Solo 2 eventos RelocationOrderCreated en total (1 de /orders/plan + 1 del primer /events)
    assert len(publisher.by_type(EventType.RELOCATION_ORDER_CREATED)) == 2

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.json() == {
        "service": "relocation",
        "total_orders": 2,
        "by_status": {"CANCELLED": 1, "PENDING": 1},
        "total_vehicles_relocated": 0,
    }
