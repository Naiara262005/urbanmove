"""Tests unitarios de HttpBackendGateway con httpx.MockTransport."""

import httpx
import pytest

from apps.maintenance_app.clients import HttpBackendGateway, UpstreamServiceError
from apps.maintenance_app.config import MaintenanceAppSettings
from apps.maintenance_app.middleware import CORRELATION_ID_HEADER
from shared.logging import correlation_context


def _settings() -> MaintenanceAppSettings:
    return MaintenanceAppSettings(
        urbanmove_environment="test",
        inventory_service_url="http://inventory.test",
        availability_service_url="http://availability.test",
        maintenance_service_url="http://maintenance.test",
        relocation_service_url="http://relocation.test",
    )


def test_gateway_propagates_correlation_id_and_routes_to_all_four_services() -> None:
    recorded: list[tuple[str, str, str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        recorded.append(
            (request.method, str(request.url), request.headers.get(CORRELATION_ID_HEADER, ""))
        )
        if request.url.host == "availability.test":
            return httpx.Response(200, json=[{"vehicle_id": "scooter-1", "status": "LOW_BATTERY"}])
        if request.url.host == "inventory.test":
            return httpx.Response(201, json={"vehicle_id": "bike-new"})
        if request.url.host == "maintenance.test":
            return httpx.Response(200, json=[{"order_id": "m-1", "status": "OPEN"}])
        if request.url.host == "relocation.test":
            return httpx.Response(200, json=[{"order_id": "r-1", "status": "PENDING"}])
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(_handler)) as client:
        gateway = HttpBackendGateway(_settings(), http_client=client)
        with correlation_context("corr-gateway-42"):
            assert len(gateway.list_fleet(status="LOW_BATTERY", zone_id="zone-a")) == 1
            assert gateway.register_vehicle_purchase({"vehicle_id": "bike-new"}) == {
                "vehicle_id": "bike-new"
            }
            assert len(gateway.list_maintenance_orders(status="OPEN")) == 1
            assert len(gateway.list_relocation_orders(status="PENDING")) == 1

    assert len(recorded) == 4
    assert all(corr == "corr-gateway-42" for _, _, corr in recorded)
    assert "status=LOW_BATTERY" in recorded[0][1]
    assert "zone_id=zone-a" in recorded[0][1]


def test_gateway_propagates_4xx_detail_and_translates_5xx_or_timeout_to_503() -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "maintenance.test":
            return httpx.Response(409, json={"detail": "Vehicle already has an active order"})
        if request.url.host == "relocation.test":
            return httpx.Response(502, text="Bad Gateway")
        msg = "connection timed out"
        raise httpx.ConnectTimeout(msg)

    with httpx.Client(transport=httpx.MockTransport(_handler)) as client:
        gateway = HttpBackendGateway(_settings(), http_client=client)

        with pytest.raises(UpstreamServiceError) as exc_409:
            gateway.create_maintenance_order({"vehicle_id": "bike-1"})
        assert exc_409.value.status_code == 409
        assert exc_409.value.service == "maintenance"
        assert "active order" in exc_409.value.detail

        with pytest.raises(UpstreamServiceError) as exc_502:
            gateway.list_relocation_orders()
        assert exc_502.value.status_code == 503
        assert exc_502.value.service == "relocation"

        with pytest.raises(UpstreamServiceError) as exc_timeout:
            gateway.list_fleet()
        assert exc_timeout.value.status_code == 503
        assert exc_timeout.value.service == "availability"
