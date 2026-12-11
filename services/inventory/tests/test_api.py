"""Tests unitarios de la capa API FastAPI de inventory."""

from fastapi.testclient import TestClient

from services.inventory.api.main import create_app
from services.inventory.api.middleware import CORRELATION_ID_HEADER
from services.inventory.infrastructure import (
    InMemoryInventoryRepository,
    InventorySettings,
)
from shared.events import EventType, InMemoryEventPublisher


def _build_test_client() -> tuple[TestClient, InMemoryEventPublisher]:
    repo = InMemoryInventoryRepository()
    publisher = InMemoryEventPublisher()
    settings = InventorySettings(
        urbanmove_environment="test",
        urbanmove_service_name="inventory",
    )
    app = create_app(
        settings=settings,
        repository=repo,
        event_publisher=publisher,
    )
    return TestClient(app), publisher


def test_health_endpoint_and_correlation_id() -> None:
    client, _ = _build_test_client()

    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "service": "inventory"}
    assert CORRELATION_ID_HEADER in resp.headers

    traced = client.get("/health", headers={CORRELATION_ID_HEADER: "trace-inv-42"})
    assert traced.headers[CORRELATION_ID_HEADER] == "trace-inv-42"


def test_inventory_endpoints_and_domain_events() -> None:
    client, publisher = _build_test_client()

    create_resp = client.post(
        "/vehicles",
        json={
            "vehicle_id": "bike-api-10",
            "vehicle_type": "BICYCLE",
            "model": "UrbanBike GT",
            "purchase_date": "2026-09-10",
            "zone_id": "zone-center",
        },
        headers={CORRELATION_ID_HEADER: "corr-purchase-1"},
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["vehicle_id"] == "bike-api-10"
    assert body["administrative_status"] == "ACTIVE"

    purchased_events = publisher.by_type(EventType.VEHICLE_PURCHASED)
    assert len(purchased_events) == 1
    assert purchased_events[0].correlation_id == "corr-purchase-1"
    assert purchased_events[0].payload["vehicle_id"] == "bike-api-10"

    # Duplicado -> 409 Conflict
    dup_resp = client.post(
        "/vehicles",
        json={
            "vehicle_id": "bike-api-10",
            "vehicle_type": "BICYCLE",
            "model": "UrbanBike GT",
            "purchase_date": "2026-09-10",
            "zone_id": "zone-center",
        },
    )
    assert dup_resp.status_code == 409

    # Listado filtrado
    list_resp = client.get(
        "/vehicles",
        params={"zone_id": "zone-center", "vehicle_type": "BICYCLE"},
    )
    assert list_resp.status_code == 200
    assert [v["vehicle_id"] for v in list_resp.json()] == ["bike-api-10"]

    # Consulta individual + 404
    assert client.get("/vehicles/bike-api-10").status_code == 200
    assert client.get("/vehicles/does-not-exist").status_code == 404

    # Baja definitiva -> emite VehicleRetired y bloquea modificaciones futuras (409)
    retire_resp = client.patch(
        "/vehicles/bike-api-10/status",
        json={"administrative_status": "DECOMMISSIONED"},
        headers={CORRELATION_ID_HEADER: "corr-retire-1"},
    )
    assert retire_resp.status_code == 200
    assert retire_resp.json()["administrative_status"] == "DECOMMISSIONED"
    retired_events = publisher.by_type(EventType.VEHICLE_RETIRED)
    assert len(retired_events) == 1
    assert retired_events[0].correlation_id == "corr-retire-1"

    reactivate_resp = client.patch(
        "/vehicles/bike-api-10/status",
        json={"administrative_status": "ACTIVE"},
    )
    assert reactivate_resp.status_code == 409
