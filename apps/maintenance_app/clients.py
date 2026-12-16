"""Cliente HTTP desacoplado (httpx) hacia los 4 microservicios de operaciones."""

from typing import Any, Literal, Protocol

import httpx

from apps.maintenance_app.config import MaintenanceAppSettings
from apps.maintenance_app.middleware import CORRELATION_ID_HEADER
from shared.logging import ensure_correlation_id

ServiceKey = Literal["inventory", "availability", "maintenance", "relocation"]

_HTTP_CLIENT_ERROR = 400
_HTTP_SERVER_ERROR = 500
_HTTP_SERVICE_UNAVAILABLE = 503


class UpstreamServiceError(Exception):
    """Error al comunicarse con uno de los microservicios backend.

    - Errores 4xx del microservicio se propagan con su mismo status_code y detalle.
    - Timeouts, errores de red o 5xx se traducen a 503 Service Unavailable.
    """

    def __init__(self, *, service: str, status_code: int, detail: str) -> None:
        self.service = service
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"[{service}] HTTP {status_code}: {detail}")


class BackendGateway(Protocol):
    """Puerto de salida desacoplado para hablar con los 4 microservicios."""

    def list_fleet(
        self,
        *,
        zone_id: str | None = None,
        status: str | None = None,
        vehicle_type: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def list_inventory_vehicles(
        self,
        *,
        zone_id: str | None = None,
        vehicle_type: str | None = None,
        administrative_status: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def register_vehicle_purchase(self, payload: dict[str, Any]) -> dict[str, Any]: ...

    def list_maintenance_orders(
        self,
        *,
        vehicle_id: str | None = None,
        status: str | None = None,
        task_type: str | None = None,
        assigned_technician: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def create_maintenance_order(self, payload: dict[str, Any]) -> dict[str, Any]: ...

    def assign_maintenance_order(
        self, order_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]: ...

    def withdraw_maintenance_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def start_maintenance_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def complete_maintenance_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def list_relocation_orders(
        self,
        *,
        status: str | None = None,
        source_zone_id: str | None = None,
        target_zone_id: str | None = None,
        vehicle_type: str | None = None,
        assigned_operator: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def assign_relocation_order(self, order_id: str, payload: dict[str, Any]) -> dict[str, Any]: ...

    def start_relocation_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...

    def complete_relocation_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]: ...


class HttpBackendGateway:
    """Adaptador HTTP real (httpx) con timeouts y propagacion de X-Correlation-ID."""

    def __init__(
        self,
        settings: MaintenanceAppSettings,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._urls: dict[ServiceKey, str] = {
            "inventory": settings.inventory_service_url.rstrip("/"),
            "availability": settings.availability_service_url.rstrip("/"),
            "maintenance": settings.maintenance_service_url.rstrip("/"),
            "relocation": settings.relocation_service_url.rstrip("/"),
        }
        self._timeout = settings.http_timeout_seconds
        self._external_client = http_client

    def _request(
        self,
        service: ServiceKey,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._urls[service]}{path}"
        headers = {CORRELATION_ID_HEADER: ensure_correlation_id()}
        cleaned_params = {k: v for k, v in (params or {}).items() if v is not None}

        try:
            if self._external_client is not None:
                response = self._external_client.request(
                    method,
                    url,
                    params=cleaned_params or None,
                    json=json_body,
                    headers=headers,
                )
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.request(
                        method,
                        url,
                        params=cleaned_params or None,
                        json=json_body,
                        headers=headers,
                    )
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise UpstreamServiceError(
                service=service,
                status_code=_HTTP_SERVICE_UNAVAILABLE,
                detail=f"Service '{service}' is unavailable: {exc}",
            ) from exc

        if response.status_code >= _HTTP_SERVER_ERROR:
            raise UpstreamServiceError(
                service=service,
                status_code=_HTTP_SERVICE_UNAVAILABLE,
                detail=f"Service '{service}' returned HTTP {response.status_code}",
            )

        if response.status_code >= _HTTP_CLIENT_ERROR:
            detail = self._extract_error_detail(response)
            raise UpstreamServiceError(
                service=service,
                status_code=response.status_code,
                detail=detail,
            )

        return response.json()

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return response.text[:200] or f"HTTP {response.status_code}"
        if isinstance(data, dict) and "detail" in data:
            return str(data["detail"])
        return str(data)

    # --- Availability ---
    def list_fleet(
        self,
        *,
        zone_id: str | None = None,
        status: str | None = None,
        vehicle_type: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {
            k: v
            for k, v in {
                "zone_id": zone_id,
                "status": status,
                "vehicle_type": vehicle_type,
            }.items()
            if v is not None
        }
        result: list[dict[str, Any]] = self._request(
            "availability", "GET", "/vehicles", params=params
        )
        return result

    # --- Inventory ---
    def list_inventory_vehicles(
        self,
        *,
        zone_id: str | None = None,
        vehicle_type: str | None = None,
        administrative_status: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {
            k: v
            for k, v in {
                "zone_id": zone_id,
                "vehicle_type": vehicle_type,
                "administrative_status": administrative_status,
            }.items()
            if v is not None
        }
        result: list[dict[str, Any]] = self._request("inventory", "GET", "/vehicles", params=params)
        return result

    def register_vehicle_purchase(self, payload: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = self._request("inventory", "POST", "/vehicles", json_body=payload)
        return result

    # --- Maintenance ---
    def list_maintenance_orders(
        self,
        *,
        vehicle_id: str | None = None,
        status: str | None = None,
        task_type: str | None = None,
        assigned_technician: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {
            k: v
            for k, v in {
                "vehicle_id": vehicle_id,
                "status": status,
                "task_type": task_type,
                "assigned_technician": assigned_technician,
            }.items()
            if v is not None
        }
        result: list[dict[str, Any]] = self._request("maintenance", "GET", "/orders", params=params)
        return result

    def create_maintenance_order(self, payload: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = self._request("maintenance", "POST", "/orders", json_body=payload)
        return result

    def assign_maintenance_order(self, order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "maintenance", "PATCH", f"/orders/{order_id}/assign", json_body=payload
        )
        return result

    def withdraw_maintenance_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "maintenance", "POST", f"/orders/{order_id}/withdraw", json_body=payload
        )
        return result

    def start_maintenance_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "maintenance", "POST", f"/orders/{order_id}/start", json_body=payload
        )
        return result

    def complete_maintenance_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "maintenance", "POST", f"/orders/{order_id}/complete", json_body=payload
        )
        return result

    # --- Relocation ---
    def list_relocation_orders(
        self,
        *,
        status: str | None = None,
        source_zone_id: str | None = None,
        target_zone_id: str | None = None,
        vehicle_type: str | None = None,
        assigned_operator: str | None = None,
    ) -> list[dict[str, Any]]:
        params = {
            k: v
            for k, v in {
                "status": status,
                "source_zone_id": source_zone_id,
                "target_zone_id": target_zone_id,
                "vehicle_type": vehicle_type,
                "assigned_operator": assigned_operator,
            }.items()
            if v is not None
        }
        result: list[dict[str, Any]] = self._request("relocation", "GET", "/orders", params=params)
        return result

    def assign_relocation_order(self, order_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "relocation", "PATCH", f"/orders/{order_id}/assign", json_body=payload
        )
        return result

    def start_relocation_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "relocation", "POST", f"/orders/{order_id}/start", json_body=payload
        )
        return result

    def complete_relocation_order(
        self, order_id: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "relocation", "POST", f"/orders/{order_id}/complete", json_body=payload
        )
        return result
