"""Rutas FastAPI de la App de Mantenimiento (UI HTML + endpoints BFF /api/*)."""

from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import HTMLResponse

from apps.maintenance_app.clients import BackendGateway
from apps.maintenance_app.schemas import (
    AssignOperatorRequest,
    AssignTechnicianRequest,
    CompleteMaintenanceRequest,
    CompleteRelocationRequest,
    CreateMaintenanceOrderRequest,
    HealthResponse,
    RegisterVehiclePurchaseRequest,
    StartMaintenanceRequest,
    StartRelocationRequest,
    WithdrawOrderRequest,
)

_INDEX_HTML_PATH = Path(__file__).resolve().parent / "static" / "index.html"

router = APIRouter()


def get_gateway(request: Request) -> BackendGateway:
    """Obtiene el gateway HTTP inyectado en el estado de la aplicacion."""
    gateway: BackendGateway = request.app.state.gateway
    return gateway


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def render_ui() -> HTMLResponse:
    """Sirve la interfaz web ligera de Mantenimiento y Operaciones."""
    return HTMLResponse(content=_INDEX_HTML_PATH.read_text(encoding="utf-8"))


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Devuelve el estado de salud de la aplicacion."""
    return HealthResponse()


# ------------------------------------------------------ 1. Flota y alertas
@router.get("/api/fleet", tags=["fleet"])
def list_fleet(
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    zone_id: Annotated[str | None, Query()] = None,
    vehicle_status: Annotated[str | None, Query(alias="status")] = None,
    vehicle_type: Annotated[str | None, Query()] = None,
) -> list[dict[str, Any]]:
    """Consulta recursos en availability (bateria baja, averia o estado de flota)."""
    return gateway.list_fleet(zone_id=zone_id, status=vehicle_status, vehicle_type=vehicle_type)


# ----------------------------------------- 2-4. Ordenes de mantenimiento
@router.get("/api/maintenance/orders", tags=["maintenance"])
def list_maintenance_orders(
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    vehicle_id: Annotated[str | None, Query()] = None,
    order_status: Annotated[str | None, Query(alias="status")] = None,
    task_type: Annotated[str | None, Query()] = None,
    assigned_technician: Annotated[str | None, Query()] = None,
) -> list[dict[str, Any]]:
    """Lista ordenes de mantenimiento (incluidas las creadas por lambda_maintenance_detector)."""
    return gateway.list_maintenance_orders(
        vehicle_id=vehicle_id,
        status=order_status,
        task_type=task_type,
        assigned_technician=assigned_technician,
    )


@router.post(
    "/api/maintenance/orders",
    status_code=status.HTTP_201_CREATED,
    tags=["maintenance"],
)
def create_maintenance_order(
    payload: CreateMaintenanceOrderRequest,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
) -> dict[str, Any]:
    """Crea una orden de recarga, reparacion o revision en services/maintenance."""
    return gateway.create_maintenance_order(payload.model_dump(exclude_none=True))


@router.patch("/api/maintenance/orders/{order_id}/assign", tags=["maintenance"])
def assign_maintenance_order(
    order_id: str,
    payload: AssignTechnicianRequest,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
) -> dict[str, Any]:
    """Asigna un tecnico a una orden de mantenimiento."""
    return gateway.assign_maintenance_order(order_id, payload.model_dump())


@router.post("/api/maintenance/orders/{order_id}/withdraw", tags=["maintenance"])
def withdraw_maintenance_order(
    order_id: str,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    payload: WithdrawOrderRequest | None = None,
) -> dict[str, Any]:
    """Retira un recurso de disponibilidad publica."""
    body = payload.model_dump(exclude_none=True) if payload is not None else None
    return gateway.withdraw_maintenance_order(order_id, body)


@router.post("/api/maintenance/orders/{order_id}/start", tags=["maintenance"])
def start_maintenance_order(
    order_id: str,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    payload: StartMaintenanceRequest | None = None,
) -> dict[str, Any]:
    """Registra el inicio de recarga, reparacion o revision."""
    body = payload.model_dump(exclude_none=True) if payload is not None else None
    return gateway.start_maintenance_order(order_id, body)


@router.post("/api/maintenance/orders/{order_id}/complete", tags=["maintenance"])
def complete_maintenance_order(
    order_id: str,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    payload: CompleteMaintenanceRequest | None = None,
) -> dict[str, Any]:
    """Completa la orden y vuelve a poner el recurso en servicio."""
    body = payload.model_dump(exclude_none=True) if payload is not None else None
    return gateway.complete_maintenance_order(order_id, body)


# ----------------------------------------- 5. Compras / incorporacion
@router.get("/api/inventory/vehicles", tags=["inventory"])
def list_inventory_vehicles(
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    zone_id: Annotated[str | None, Query()] = None,
    vehicle_type: Annotated[str | None, Query()] = None,
    administrative_status: Annotated[str | None, Query()] = None,
) -> list[dict[str, Any]]:
    """Lista activos registrados en services/inventory."""
    return gateway.list_inventory_vehicles(
        zone_id=zone_id,
        vehicle_type=vehicle_type,
        administrative_status=administrative_status,
    )


@router.post(
    "/api/inventory/vehicles",
    status_code=status.HTTP_201_CREATED,
    tags=["inventory"],
)
def register_vehicle_purchase(
    payload: RegisterVehiclePurchaseRequest,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
) -> dict[str, Any]:
    """Registra la compra o incorporacion de una bicicleta o patinete nuevo."""
    return gateway.register_vehicle_purchase(payload.model_dump(mode="json"))


# ----------------------------------------- 6-7. Ordenes de recolocacion
@router.get("/api/relocation/orders", tags=["relocation"])
def list_relocation_orders(
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    order_status: Annotated[str | None, Query(alias="status")] = None,
    source_zone_id: Annotated[str | None, Query()] = None,
    target_zone_id: Annotated[str | None, Query()] = None,
    vehicle_type: Annotated[str | None, Query()] = None,
    assigned_operator: Annotated[str | None, Query()] = None,
) -> list[dict[str, Any]]:
    """Consulta ordenes de recolocacion generadas por el sistema."""
    return gateway.list_relocation_orders(
        status=order_status,
        source_zone_id=source_zone_id,
        target_zone_id=target_zone_id,
        vehicle_type=vehicle_type,
        assigned_operator=assigned_operator,
    )


@router.patch("/api/relocation/orders/{order_id}/assign", tags=["relocation"])
def assign_relocation_order(
    order_id: str,
    payload: AssignOperatorRequest,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
) -> dict[str, Any]:
    """Marca una orden de recolocacion como asignada."""
    return gateway.assign_relocation_order(order_id, payload.model_dump())


@router.post("/api/relocation/orders/{order_id}/start", tags=["relocation"])
def start_relocation_order(
    order_id: str,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    payload: StartRelocationRequest | None = None,
) -> dict[str, Any]:
    """Marca una orden de recolocacion como en curso."""
    body = payload.model_dump(exclude_none=True) if payload is not None else None
    return gateway.start_relocation_order(order_id, body)


@router.post("/api/relocation/orders/{order_id}/complete", tags=["relocation"])
def complete_relocation_order(
    order_id: str,
    gateway: Annotated[BackendGateway, Depends(get_gateway)],
    payload: CompleteRelocationRequest | None = None,
) -> dict[str, Any]:
    """Marca una orden de recolocacion como completada."""
    body = payload.model_dump(exclude_none=True) if payload is not None else None
    return gateway.complete_relocation_order(order_id, body)
