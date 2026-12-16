"""Endpoints FastAPI del microservicio maintenance (cero logica de negocio)."""

from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from services.maintenance.api.dependencies import (
    get_assign_order_use_case,
    get_cancel_order_use_case,
    get_complete_order_use_case,
    get_create_order_use_case,
    get_get_order_use_case,
    get_list_orders_use_case,
    get_start_work_use_case,
    get_withdraw_order_use_case,
)
from services.maintenance.api.schemas import (
    AssignOrderRequest,
    CancelOrderRequest,
    CompleteOrderRequest,
    CreateOrderRequest,
    HealthResponse,
    MaintenanceMetricsResponse,
    MaintenanceOrderResponse,
    StartWorkRequest,
    WithdrawOrderRequest,
)
from services.maintenance.application.use_cases import (
    AssignMaintenanceOrder,
    CancelMaintenanceOrder,
    CompleteMaintenanceOrder,
    CreateMaintenanceOrder,
    GetMaintenanceOrder,
    ListMaintenanceOrders,
    StartMaintenanceWork,
    WithdrawVehicleForMaintenance,
)
from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Devuelve el estado de salud del microservicio."""
    return HealthResponse()


@router.get("/metrics", response_model=MaintenanceMetricsResponse, tags=["observability"])
def get_metrics(
    use_case: Annotated[ListMaintenanceOrders, Depends(get_list_orders_use_case)],
) -> MaintenanceMetricsResponse:
    """Expone metricas basicas de ordenes de mantenimiento por estado y tipo."""
    orders = use_case.execute()
    status_counts = Counter(order.status.value for order in orders)
    task_counts = Counter(order.task_type.value for order in orders)
    return MaintenanceMetricsResponse(
        total_orders=len(orders),
        by_status=dict(sorted(status_counts.items())),
        by_task_type=dict(sorted(task_counts.items())),
    )


@router.post(
    "/orders",
    response_model=MaintenanceOrderResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["maintenance"],
)
def create_order(
    payload: CreateOrderRequest,
    use_case: Annotated[CreateMaintenanceOrder, Depends(get_create_order_use_case)],
) -> MaintenanceOrderResponse:
    """Crea una orden de mantenimiento y publica MaintenanceOrderCreated."""
    order = use_case.execute(
        vehicle_id=payload.vehicle_id,
        task_type=payload.task_type,
        reason=payload.reason,
        zone_id=payload.zone_id,
        assigned_technician=payload.assigned_technician,
        notes=payload.notes,
    )
    return MaintenanceOrderResponse.from_entity(order)


@router.get(
    "/orders",
    response_model=list[MaintenanceOrderResponse],
    tags=["maintenance"],
)
def list_orders(
    use_case: Annotated[ListMaintenanceOrders, Depends(get_list_orders_use_case)],
    vehicle_id: Annotated[str | None, Query()] = None,
    order_status: Annotated[MaintenanceOrderStatus | None, Query(alias="status")] = None,
    task_type: Annotated[MaintenanceTaskType | None, Query()] = None,
    assigned_technician: Annotated[str | None, Query()] = None,
) -> list[MaintenanceOrderResponse]:
    """Lista ordenes de mantenimiento filtrando por vehiculo, estado, tipo o tecnico."""
    orders = use_case.execute(
        vehicle_id=vehicle_id,
        status=order_status,
        task_type=task_type,
        assigned_technician=assigned_technician,
    )
    return [MaintenanceOrderResponse.from_entity(order) for order in orders]


@router.get(
    "/orders/{order_id}",
    response_model=MaintenanceOrderResponse,
    tags=["maintenance"],
)
def get_order(
    order_id: str,
    use_case: Annotated[GetMaintenanceOrder, Depends(get_get_order_use_case)],
) -> MaintenanceOrderResponse:
    """Consulta una orden de mantenimiento por su identificador."""
    order = use_case.execute(order_id)
    return MaintenanceOrderResponse.from_entity(order)


@router.patch(
    "/orders/{order_id}/assign",
    response_model=MaintenanceOrderResponse,
    tags=["maintenance"],
)
def assign_order(
    order_id: str,
    payload: AssignOrderRequest,
    use_case: Annotated[AssignMaintenanceOrder, Depends(get_assign_order_use_case)],
) -> MaintenanceOrderResponse:
    """Asigna un tecnico a una orden de mantenimiento activa."""
    order = use_case.execute(order_id=order_id, technician_id=payload.technician_id)
    return MaintenanceOrderResponse.from_entity(order)


@router.post(
    "/orders/{order_id}/withdraw",
    response_model=MaintenanceOrderResponse,
    tags=["maintenance"],
)
def withdraw_vehicle(
    order_id: str,
    use_case: Annotated[WithdrawVehicleForMaintenance, Depends(get_withdraw_order_use_case)],
    payload: WithdrawOrderRequest | None = None,
) -> MaintenanceOrderResponse:
    """Retira el vehiculo de la via publica y publica VehicleWithdrawnForMaintenance."""
    order = use_case.execute(
        order_id=order_id,
        technician_id=payload.technician_id if payload is not None else None,
    )
    return MaintenanceOrderResponse.from_entity(order)


@router.post(
    "/orders/{order_id}/start",
    response_model=MaintenanceOrderResponse,
    tags=["maintenance"],
)
def start_work(
    order_id: str,
    use_case: Annotated[StartMaintenanceWork, Depends(get_start_work_use_case)],
    payload: StartWorkRequest | None = None,
) -> MaintenanceOrderResponse:
    """Registra el inicio de recarga, reparacion o revision."""
    order = use_case.execute(
        order_id=order_id,
        task_type=payload.task_type if payload is not None else None,
        technician_id=payload.technician_id if payload is not None else None,
        notes=payload.notes if payload is not None else None,
    )
    return MaintenanceOrderResponse.from_entity(order)


@router.post(
    "/orders/{order_id}/complete",
    response_model=MaintenanceOrderResponse,
    tags=["maintenance"],
)
def complete_order(
    order_id: str,
    use_case: Annotated[CompleteMaintenanceOrder, Depends(get_complete_order_use_case)],
    payload: CompleteOrderRequest | None = None,
) -> MaintenanceOrderResponse:
    """Completa la orden y publica VehicleReturnedToService."""
    order = use_case.execute(
        order_id=order_id,
        zone_id=payload.zone_id if payload is not None else None,
        battery_level=payload.battery_level if payload is not None else None,
        notes=payload.notes if payload is not None else None,
    )
    return MaintenanceOrderResponse.from_entity(order)


@router.post(
    "/orders/{order_id}/cancel",
    response_model=MaintenanceOrderResponse,
    tags=["maintenance"],
)
def cancel_order(
    order_id: str,
    use_case: Annotated[CancelMaintenanceOrder, Depends(get_cancel_order_use_case)],
    payload: CancelOrderRequest | None = None,
) -> MaintenanceOrderResponse:
    """Cancela una orden abierta y libera el bloqueo activo del vehiculo."""
    order = use_case.execute(
        order_id=order_id,
        notes=payload.notes if payload is not None else None,
    )
    return MaintenanceOrderResponse.from_entity(order)
