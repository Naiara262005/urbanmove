"""Tests unitarios de la capa API FastAPI de availability."""

from fastapi.testclient import TestClient

from services.availability.api.main import create_app
from services.availability.api.middleware import CORRELATION_ID_HEADER
from services.availability.infrastructure import (
    AvailabilitySettings,
    InMemoryAvailabilityRepository,
)
from shared.events import EventFactory, EventType, InMemoryEventPublisher
from shared.idempotency import InMemoryProcessedEventsStore


def _build_test_client() -> tuple[TestClient, InMemoryEventPublisher]:
    repo = InMemoryAvailabilityRepository()
    publisher = InMemoryEventPublisher()
    store = InMemoryProcessedEventsStore()
    settings = AvailabilitySettings(
        urbanmove_environment="test",
        urbanmove_service_name="availability",
        low_battery_threshold=20,
    )
    app = create_app(
        settings=settings,
        repository=repo,
        event_publisher=publisher,
        processed_events_store=store,
    )
    return TestClient(app), publisher


def test_health_endpoint_and_generated_correlation_id() -> None:
    client, _ = _build_test_client()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "availability"}
    assert CORRELATION_ID_HEADER in response.headers
    assert len(response.headers[CORRELATION_ID_HEADER]) > 0


def test_correlation_id_is_propagated_from_request_header() -> None:
    client, _ = _build_test_client()

    response = client.get("/health", headers={CORRELATION_ID_HEADER: "trace-abc-123"})

    assert response.status_code == 200
    assert response.headers[CORRELATION_ID_HEADER] == "trace-abc-123"


def test_vehicle_crud_state_transitions_and_battery_event() -> None:
    client, publisher = _build_test_client()

    # Alta del vehiculo
    create_resp = client.post(
        "/vehicles",
        json={
            "vehicle_id": "bike-api-1",
            "vehicle_type": "BICYCLE",
            "zone_id": "zone-center",
            "battery_level": 90,
        },
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["status"] == "AVAILABLE"
    assert body["is_reservable"] is True

    # Duplicado -> 409
    dup_resp = client.post(
        "/vehicles",
        json={
            "vehicle_id": "bike-api-1",
            "vehicle_type": "BICYCLE",
            "zone_id": "zone-center",
        },
    )
    assert dup_resp.status_code == 409

    # Listado filtrado por zona y estado
    list_resp = client.get("/vehicles", params={"zone_id": "zone-center", "status": "AVAILABLE"})
    assert list_resp.status_code == 200
    assert [v["vehicle_id"] for v in list_resp.json()] == ["bike-api-1"]

    # Transicion legal AVAILABLE -> RESERVED
    reserve_resp = client.patch(
        "/vehicles/bike-api-1/state",
        json={"target_state": "RESERVED"},
    )
    assert reserve_resp.status_code == 200
    assert reserve_resp.json()["status"] == "RESERVED"
    assert reserve_resp.json()["is_reservable"] is False

    # Transicion ilegal RESERVED -> CHARGING -> 409
    illegal_resp = client.patch(
        "/vehicles/bike-api-1/state",
        json={"target_state": "CHARGING"},
    )
    assert illegal_resp.status_code == 409
    assert illegal_resp.json()["current_state"] == "RESERVED"
    assert illegal_resp.json()["target_state"] == "CHARGING"

    # Paso a IN_USE y reporte de bateria baja con correlation_id explicito
    assert (
        client.patch(
            "/vehicles/bike-api-1/state",
            json={"target_state": "IN_USE"},
        ).status_code
        == 200
    )
    battery_resp = client.patch(
        "/vehicles/bike-api-1/battery",
        json={"battery_level": 14},
        headers={CORRELATION_ID_HEADER: "corr-battery-99"},
    )
    assert battery_resp.status_code == 200
    assert battery_resp.json()["status"] == "LOW_BATTERY"
    assert len(publisher.by_type(EventType.VEHICLE_BATTERY_LOW)) == 1
    assert publisher.events[0].correlation_id == "corr-battery-99"

    # Consulta de vehiculo inexistente -> 404
    assert client.get("/vehicles/non-existent").status_code == 404


def test_events_endpoint_enforces_idempotency() -> None:
    client, _ = _build_test_client()
    factory = EventFactory(source="inventory")
    event = factory.create(
        EventType.VEHICLE_PURCHASED,
        payload={
            "vehicle_id": "scooter-evt-1",
            "vehicle_type": "SCOOTER",
            "zone_id": "zone-south",
            "battery_level": 100,
        },
        correlation_id="corr-evt-1",
    )

    first = client.post(
        "/events", content=event.to_json(), headers={"Content-Type": "application/json"}
    )
    assert first.status_code == 200
    assert first.json()["processed"] is True

    second = client.post(
        "/events", content=event.to_json(), headers={"Content-Type": "application/json"}
    )
    assert second.status_code == 200
    assert second.json()["processed"] is False

    fetched = client.get("/vehicles/scooter-evt-1")
    assert fetched.status_code == 200
    assert fetched.json()["zone_id"] == "zone-south"

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.json() == {
        "service": "availability",
        "total_vehicles": 1,
        "by_status": {"AVAILABLE": 1},
        "by_zone": {"zone-south": 1},
    }
