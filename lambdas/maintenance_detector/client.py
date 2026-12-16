"""Puerto MaintenanceClient y adaptadores HTTP (con reintentos) e InMemory."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import httpx

TaskTypeLiteral = Literal["RECHARGE", "REPAIR", "INSPECTION"]

_HTTP_CREATED = 201
_HTTP_CONFLICT = 409
_HTTP_SERVER_ERROR = 500


class MaintenanceClientError(Exception):
    """Error al comunicarse con el microservicio maintenance."""


@dataclass(frozen=True)
class MaintenanceOrderCommand:
    """Comando de creacion de orden alineado con CreateOrderRequest de maintenance."""

    vehicle_id: str
    task_type: TaskTypeLiteral
    reason: str
    zone_id: str
    notes: str | None = None

    def to_payload(self) -> dict[str, Any]:
        """Serializa el comando al contrato exacto de POST /orders en maintenance."""
        payload: dict[str, Any] = {
            "vehicle_id": self.vehicle_id,
            "task_type": self.task_type,
            "reason": self.reason,
            "zone_id": self.zone_id,
        }
        if self.notes is not None:
            payload["notes"] = self.notes
        return payload


@dataclass(frozen=True)
class MaintenanceOrderResult:
    """Resultado de solicitar una orden al microservicio maintenance."""

    created: bool
    already_active: bool
    order_id: str | None = None


class MaintenanceClient(Protocol):
    """Puerto de salida desacoplado para crear ordenes en services/maintenance."""

    def create_order(
        self,
        command: MaintenanceOrderCommand,
        *,
        correlation_id: str,
    ) -> MaintenanceOrderResult:
        """Crea una orden de mantenimiento propagando X-Correlation-ID."""
        ...


class HttpMaintenanceClient:
    """Adaptador HTTP con timeout y reintentos controlados contra services/maintenance."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float = 5.0,
        max_retries: int = 3,
        backoff_seconds: float = 0.2,
        http_client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if not base_url.strip():
            msg = "base_url must be a non-empty URL"
            raise ValueError(msg)
        if max_retries < 1:
            msg = "max_retries must be >= 1"
            raise ValueError(msg)
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._backoff_seconds = backoff_seconds
        self._external_client = http_client
        self._sleep = sleep_fn

    def create_order(
        self,
        command: MaintenanceOrderCommand,
        *,
        correlation_id: str,
    ) -> MaintenanceOrderResult:
        """Envía POST /orders con reintentos controlados ante errores 5xx o de red."""
        url = f"{self._base_url}/orders"
        headers = {"X-Correlation-ID": correlation_id}
        payload = command.to_payload()

        last_error: Exception | None = None
        for attempt in range(1, self._max_retries + 1):
            try:
                response = self._post(url=url, payload=payload, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self._max_retries:
                    self._sleep(self._backoff_seconds * attempt)
                    continue
                msg = f"Maintenance service unavailable after {self._max_retries} attempts: {exc}"
                raise MaintenanceClientError(msg) from exc

            if response.status_code == _HTTP_CREATED:
                data = response.json()
                return MaintenanceOrderResult(
                    created=True,
                    already_active=False,
                    order_id=str(data.get("order_id", "")) or None,
                )

            if response.status_code == _HTTP_CONFLICT:
                return MaintenanceOrderResult(
                    created=False,
                    already_active=True,
                    order_id=None,
                )

            if response.status_code >= _HTTP_SERVER_ERROR and attempt < self._max_retries:
                self._sleep(self._backoff_seconds * attempt)
                continue

            msg = f"Maintenance service returned HTTP {response.status_code}: {response.text[:200]}"
            raise MaintenanceClientError(msg)

        msg = f"Maintenance service request failed: {last_error}"
        raise MaintenanceClientError(msg)

    def _post(
        self,
        *,
        url: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> httpx.Response:
        if self._external_client is not None:
            return self._external_client.post(
                url,
                json=payload,
                headers=headers,
                timeout=self._timeout_seconds,
            )
        with httpx.Client(timeout=self._timeout_seconds) as client:
            return client.post(url, json=payload, headers=headers)


class InMemoryMaintenanceClient:
    """Adaptador en memoria para tests unitarios sin llamadas de red."""

    def __init__(self, *, fail_always: bool = False) -> None:
        self.commands: list[tuple[MaintenanceOrderCommand, str]] = []
        self.active_vehicles: set[str] = set()
        self.fail_always = fail_always
        self._counter = 0

    def create_order(
        self,
        command: MaintenanceOrderCommand,
        *,
        correlation_id: str,
    ) -> MaintenanceOrderResult:
        if self.fail_always:
            msg = "Simulated temporary failure in maintenance service"
            raise MaintenanceClientError(msg)

        self.commands.append((command, correlation_id))
        if command.vehicle_id in self.active_vehicles:
            return MaintenanceOrderResult(created=False, already_active=True, order_id=None)

        self._counter += 1
        self.active_vehicles.add(command.vehicle_id)
        return MaintenanceOrderResult(
            created=True,
            already_active=False,
            order_id=f"order-{self._counter}",
        )
