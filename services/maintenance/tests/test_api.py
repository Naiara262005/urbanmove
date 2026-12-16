"""Tests unitarios de la capa API FastAPI de maintenance."""

from fastapi.testclient import TestClient

from services.maintenance.api.main import create_app
from services.maintenance.api.middleware import CORRELATION_ID_HEADER
from services.maintenance.infrastructure import (
    InMemoryMaintenanceRepository,
    MaintenanceSettings,
)
from shared.events import EventType, InMemoryEventPublisher


def _build_test_client() -> tuple[TestClient, InMemoryEventPublisher]:
    repo = InMemoryMaintenanceRepository()
    publisher = InMemoryEventPublisher()
    settings = MaintenanceSettings(
        urbanmove_environment="test",
        urbanmove_service_name="maintenance",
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
    assert resp.json() == {"status": "ok", "service": "maintenance"}
    assert CORRELATION_ID_HEADER in resp.headers

    traced = client.get("/health", headers={CORRELATION_ID_HEADER: "trace-maint-99"})
    assert traced.headers[CORRELATION_ID_HEADER] == "trace-maint-99"


def test_full_maintenance_api_workflow_and_events() -> None:
    client, publisher = _build_test_client()

    # Crear orden -> 201 + MaintenanceOrderCreated
    create_resp = client.post(
        "/orders",
        json={
            "vehicle_id": "bike-api-1",
            "task_type": "RECHARGE",
            "reason": "Battery at 10%",
            "zone_id": "zone-center",
        },
        headers={CORRELATION_ID_HEADER: "corr-m-1"},
    )
    assert create_resp.status_code == 201
    order_id = create_resp.json()["order_id"]
    assert create_resp.json()["status"] == "OPEN"
    assert publisher.by_type(EventType.MAINTENANCE_ORDER_CREATED)[0].correlation_id == "corr-m-1"

    # Orden activa duplicada -> 409
    dup_resp = client.post(
        "/orders",
        json={
            "vehicle_id": "bike-api-1",
            "task_type": "REPAIR",
            "reason": "Duplicate",
            "zone_id": "zone-center",
        },
    )
    assert dup_resp.status_code == 409

    # Listado y consulta (200 / 404)
    assert len(client.get("/orders", params={"status": "OPEN"}).json()) == 1
    assert client.get(f"/orders/{order_id}").status_code == 200
    assert client.get("/orders/missing-id").status_code == 404

    # Asignar tecnico
    assign_resp = client.patch(
        f"/orders/{order_id}/assign",
        json={"technician_id": "tech-luis"},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["assigned_technician"] == "tech-luis"

    # No se puede iniciar sin retirar -> 409
    assert client.post(f"/orders/{order_id}/start").status_code == 409

    # Retirar vehiculo -> VehicleWithdrawnForMaintenance
    withdraw_resp = client.post(
        f"/orders/{order_id}/withdraw",
        headers={CORRELATION_ID_HEADER: "corr-m-2"},
    )
    assert withdraw_resp.status_code == 200
    assert withdraw_resp.json()["status"] == "WITHDRAWN"
    withdrawn_events = publisher.by_type(EventType.VEHICLE_WITHDRAWN_FOR_MAINTENANCE)
    assert len(withdrawn_events) == 1
    assert withdrawn_events[0].correlation_id == "corr-m-2"

    # Iniciar recarga
    start_resp = client.post(
        f"/orders/{order_id}/start",
        json={"notes": "Connected to fast charger"},
    )
    assert start_resp.status_code == 200
    assert start_resp.json()["status"] == "IN_PROGRESS"

    # Completar y reincorporar -> VehicleReturnedToService
    complete_resp = client.post(
        f"/orders/{order_id}/complete",
        json={"zone_id": "zone-north", "battery_level": 100},
        headers={CORRELATION_ID_HEADER: "corr-m-3"},
    )
    assert complete_resp.status_code == 200
    assert complete_resp.json()["status"] == "COMPLETED"
    returned_events = publisher.by_type(EventType.VEHICLE_RETURNED_TO_SERVICE)
    assert len(returned_events) == 1
    assert returned_events[0].correlation_id == "corr-m-3"
    assert returned_events[0].payload["battery_level"] == 100


def test_cancel_order_endpoint_allows_new_order_for_same_vehicle() -> None:
    client, _ = _build_test_client()

    first = client.post(
        "/orders",
        json={
            "vehicle_id": "scooter-api-9",
            "task_type": "INSPECTION",
            "reason": "Check",
            "zone_id": "zone-a",
        },
    )
    assert first.status_code == 201
    order_id = first.json()["order_id"]

    cancel_resp = client.post(f"/orders/{order_id}/cancel", json={"notes": "Cancelled"})
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "CANCELLED"

    second = client.post(
        "/orders",
        json={
            "vehicle_id": "scooter-api-9",
            "task_type": "REPAIR",
            "reason": "Brake adjustment",
            "zone_id": "zone-a",
        },
    )
    assert second.status_code == 201

    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.json() == {
        "service": "maintenance",
        "total_orders": 2,
        "by_status": {"CANCELLED": 1, "OPEN": 1},
        "by_task_type": {"INSPECTION": 1, "REPAIR": 1},
    }
