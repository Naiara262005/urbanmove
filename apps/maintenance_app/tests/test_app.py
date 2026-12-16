"""Tests unitarios de endpoints y UI de apps/maintenance_app."""

import json

import httpx
from fastapi.testclient import TestClient

from apps.maintenance_app.clients import HttpBackendGateway
from apps.maintenance_app.config import MaintenanceAppSettings
from apps.maintenance_app.main import create_app
from apps.maintenance_app.middleware import CORRELATION_ID_HEADER


def _build_client(handler) -> TestClient:
    settings = MaintenanceAppSettings(
        urbanmove_environment="test",
        inventory_service_url="http://inventory.test",
        availability_service_url="http://availability.test",
        maintenance_service_url="http://maintenance.test",
        relocation_service_url="http://relocation.test",
    )
    raw_client = httpx.Client(transport=httpx.MockTransport(handler))
    gateway = HttpBackendGateway(settings, http_client=raw_client)
    app = create_app(settings=settings, gateway=gateway)
    return TestClient(app)


def test_ui_and_health_endpoints() -> None:
    client = _build_client(lambda _req: httpx.Response(200, json=[]))

    health = client.get("/health", headers={CORRELATION_ID_HEADER: "corr-ui-1"})
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "service": "maintenance-app"}
    assert health.headers[CORRELATION_ID_HEADER] == "corr-ui-1"

    ui = client.get("/")
    assert ui.status_code == 200
    assert "UrbanMove" in ui.text
    assert "/api/maintenance/orders" in ui.text
    assert "/api/relocation/orders" in ui.text


def test_all_seven_mandatory_operations_across_four_microservices() -> None:
    calls: list[tuple[str, str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        calls.append(
            (request.method, str(request.url), request.headers.get(CORRELATION_ID_HEADER, ""))
        )
        host = request.url.host
        path = request.url.path
        if host == "availability.test" and path == "/vehicles":
            return httpx.Response(200, json=[{"vehicle_id": "scooter-1", "status": "LOW_BATTERY"}])
        if host == "inventory.test" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            return httpx.Response(201, json={**body, "administrative_status": "ACTIVE"})
        if host == "inventory.test" and request.method == "GET":
            return httpx.Response(200, json=[{"vehicle_id": "bike-new-1"}])
        if host == "maintenance.test" and path == "/orders" and request.method == "GET":
            return httpx.Response(200, json=[{"order_id": "ord-1", "status": "OPEN"}])
        if host == "maintenance.test" and path == "/orders" and request.method == "POST":
            return httpx.Response(201, json={"order_id": "ord-1", "status": "OPEN"})
        if host == "maintenance.test" and path.endswith("/assign"):
            return httpx.Response(200, json={"order_id": "ord-1", "assigned_technician": "tech-1"})
        if host == "maintenance.test" and path.endswith("/withdraw"):
            return httpx.Response(200, json={"order_id": "ord-1", "status": "WITHDRAWN"})
        if host == "maintenance.test" and path.endswith("/start"):
            return httpx.Response(200, json={"order_id": "ord-1", "status": "IN_PROGRESS"})
        if host == "maintenance.test" and path.endswith("/complete"):
            return httpx.Response(200, json={"order_id": "ord-1", "status": "COMPLETED"})
        if host == "relocation.test" and path == "/orders":
            return httpx.Response(200, json=[{"order_id": "rel-1", "status": "PENDING"}])
        if host == "relocation.test" and path.endswith("/assign"):
            return httpx.Response(200, json={"order_id": "rel-1", "status": "ASSIGNED"})
        if host == "relocation.test" and path.endswith("/start"):
            return httpx.Response(200, json={"order_id": "rel-1", "status": "IN_PROGRESS"})
        if host == "relocation.test" and path.endswith("/complete"):
            return httpx.Response(200, json={"order_id": "rel-1", "status": "COMPLETED"})
        return httpx.Response(404, json={"detail": "Not found"})

    client = _build_client(_handler)
    hdr = {CORRELATION_ID_HEADER: "corr-ops-flow"}

    # 1. Consultar recursos con bateria baja / flota
    assert (
        client.get("/api/fleet", params={"status": "LOW_BATTERY"}, headers=hdr).status_code == 200
    )

    # 2-4. Ordenes de mantenimiento (ver, crear, asignar, retirar, iniciar, completar)
    assert (
        client.get("/api/maintenance/orders", params={"status": "OPEN"}, headers=hdr).status_code
        == 200
    )
    assert (
        client.post(
            "/api/maintenance/orders",
            json={
                "vehicle_id": "scooter-1",
                "task_type": "RECHARGE",
                "reason": "Low battery",
                "zone_id": "zone-center",
            },
            headers=hdr,
        ).status_code
        == 201
    )
    assert (
        client.patch(
            "/api/maintenance/orders/ord-1/assign",
            json={"technician_id": "tech-1"},
            headers=hdr,
        ).status_code
        == 200
    )
    assert client.post("/api/maintenance/orders/ord-1/withdraw", headers=hdr).status_code == 200
    assert client.post("/api/maintenance/orders/ord-1/start", headers=hdr).status_code == 200
    assert (
        client.post(
            "/api/maintenance/orders/ord-1/complete",
            json={"battery_level": 100},
            headers=hdr,
        ).status_code
        == 200
    )

    # 5. Registrar compra / alta en inventario
    assert (
        client.post(
            "/api/inventory/vehicles",
            json={
                "vehicle_id": "bike-new-1",
                "vehicle_type": "BICYCLE",
                "model": "UrbanBike X1",
                "purchase_date": "2026-09-15",
                "zone_id": "zone-center",
            },
            headers=hdr,
        ).status_code
        == 201
    )
    assert client.get("/api/inventory/vehicles", headers=hdr).status_code == 200

    # 6-7. Consultar y gestionar ordenes de recolocacion
    assert client.get("/api/relocation/orders", headers=hdr).status_code == 200
    assert (
        client.patch(
            "/api/relocation/orders/rel-1/assign",
            json={"operator_id": "op-1"},
            headers=hdr,
        ).status_code
        == 200
    )
    assert client.post("/api/relocation/orders/rel-1/start", headers=hdr).status_code == 200
    assert client.post("/api/relocation/orders/rel-1/complete", headers=hdr).status_code == 200

    assert len(calls) == 13
    assert all(corr == "corr-ops-flow" for _, _, corr in calls)


def test_app_error_handling_when_microservice_unavailable_or_conflict() -> None:
    def _failing_handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "inventory.test":
            return httpx.Response(409, json={"detail": "Vehicle asset already exists"})
        msg = "connection refused"
        raise httpx.ConnectError(msg)

    client = _build_client(_failing_handler)

    # 409 propagado con detalle y X-Correlation-ID
    conflict = client.post(
        "/api/inventory/vehicles",
        json={
            "vehicle_id": "dup-1",
            "vehicle_type": "SCOOTER",
            "model": "S1",
            "purchase_date": "2026-09-15",
            "zone_id": "zone-a",
        },
        headers={CORRELATION_ID_HEADER: "corr-err-409"},
    )
    assert conflict.status_code == 409
    assert conflict.headers[CORRELATION_ID_HEADER] == "corr-err-409"
    assert conflict.json()["service"] == "inventory"
    assert "already exists" in conflict.json()["detail"]

    # Servicio caido -> 503 Service Unavailable conservando X-Correlation-ID
    down = client.get("/api/fleet", headers={CORRELATION_ID_HEADER: "corr-err-503"})
    assert down.status_code == 503
    assert down.headers[CORRELATION_ID_HEADER] == "corr-err-503"
    assert down.json()["service"] == "availability"
    assert down.json()["correlation_id"] == "corr-err-503"
