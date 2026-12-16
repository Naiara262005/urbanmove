"""Endpoints FastAPI del microservicio relocation (cero logica de negocio)."""

from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from services.relocation.api.dependencies import (
    get_assign_order_use_case,
    get_cancel_order_use_case,
    get_complete_order_use_case,
    get_create_order_use_case,
    get_get_order_use_case,
    get_handle_hotspot_use_case,
    get_list_orders_use_case,
    get_plan_relocations_use_case,
    get_start_order_use_case,
)
from services.relocation.api.schemas import (
    AssignOperatorRequest,
    CancelRelocationRequest,
    CompleteRelocationRequest,
    CreateRelocationOrderRequest,
    EventAckResponse,
    HealthResponse,
    PlanRelocationsRequest,
    RelocationMetricsResponse,
    RelocationOrderResponse,
    StartRelocationRequest,
)
from services.relocation.application.use_cases import (
    AssignRelocationOrder,
    CancelRelocationOrder,
    CompleteRelocationOrder,
    CreateRelocationOrder,
    GetRelocationOrder,
    HandleDemandHotspotEvent,
    ListRelocationOrders,
    PlanRelocationsFromDemand,
    StartRelocationOrder,
)
from services.relocation.domain.entities import ZoneDemandSnapshot
from services.relocation.domain.enums import RelocationOrderStatus, VehicleType
from shared.events import DomainEvent

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Devuelve el estado de salud del microservicio."""
    return HealthResponse()


@router.get("/metrics", response_model=RelocationMetricsResponse, tags=["observability"])
def get_metrics(
    use_case: Annotated[ListRelocationOrders, Depends(get_list_orders_use_case)],
) -> RelocationMetricsResponse:
    """Expone metricas basicas de ordenes de recolocacion por estado."""
    orders = use_case.execute()
    status_counts = Counter(order.status.value for order in orders)
    relocated = sum(
        order.quantity for order in orders if order.status == RelocationOrderStatus.COMPLETED
    )
    return RelocationMetricsResponse(
        total_orders=len(orders),
        by_status=dict(sorted(status_counts.items())),
        total_vehicles_relocated=relocated,
    )


@router.post(
    "/orders",
    response_model=RelocationOrderResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["relocation"],
)
def create_order(
    payload: CreateRelocationOrderRequest,
    use_case: Annotated[CreateRelocationOrder, Depends(get_create_order_use_case)],
) -> RelocationOrderResponse:
    """Crea manualmente una orden de recolocacion y publica RelocationOrderCreated."""
    order = use_case.execute(
        source_zone_id=payload.source_zone_id,
        target_zone_id=payload.target_zone_id,
        vehicle_type=payload.vehicle_type,
        quantity=payload.quantity,
        reason=payload.reason,
        priority=payload.priority,
        assigned_operator=payload.assigned_operator,
        notes=payload.notes,
    )
    return RelocationOrderResponse.from_entity(order)


@router.post(
    "/orders/plan",
    response_model=list[RelocationOrderResponse],
    status_code=status.HTTP_201_CREATED,
    tags=["relocation"],
)
def plan_relocations(
    payload: PlanRelocationsRequest,
    use_case: Annotated[PlanRelocationsFromDemand, Depends(get_plan_relocations_use_case)],
) -> list[RelocationOrderResponse]:
    """Aplica el Strategy Pattern sobre demanda por zonas y crea las ordenes propuestas."""
    snapshots = [
        ZoneDemandSnapshot(
            zone_id=zone.zone_id,
            available_vehicles=zone.available_vehicles,
            recent_demand=zone.recent_demand,
            target_capacity=zone.target_capacity,
        )
        for zone in payload.zones
    ]
    orders = use_case.execute(
        snapshots=snapshots,
        vehicle_type=payload.vehicle_type,
        strategy_name=payload.strategy,
    )
    return [RelocationOrderResponse.from_entity(order) for order in orders]


@router.get(
    "/orders",
    response_model=list[RelocationOrderResponse],
    tags=["relocation"],
)
def list_orders(
    use_case: Annotated[ListRelocationOrders, Depends(get_list_orders_use_case)],
    order_status: Annotated[RelocationOrderStatus | None, Query(alias="status")] = None,
    source_zone_id: Annotated[str | None, Query()] = None,
    target_zone_id: Annotated[str | None, Query()] = None,
    vehicle_type: Annotated[VehicleType | None, Query()] = None,
    assigned_operator: Annotated[str | None, Query()] = None,
) -> list[RelocationOrderResponse]:
    """Lista ordenes de recolocacion filtrando opcionalmente por estado, zonas o tipo."""
    orders = use_case.execute(
        status=order_status,
        source_zone_id=source_zone_id,
        target_zone_id=target_zone_id,
        vehicle_type=vehicle_type,
        assigned_operator=assigned_operator,
    )
    return [RelocationOrderResponse.from_entity(order) for order in orders]


@router.get(
    "/orders/{order_id}",
    response_model=RelocationOrderResponse,
    tags=["relocation"],
)
def get_order(
    order_id: str,
    use_case: Annotated[GetRelocationOrder, Depends(get_get_order_use_case)],
) -> RelocationOrderResponse:
    """Consulta una orden de recolocacion por su identificador."""
    order = use_case.execute(order_id)
    return RelocationOrderResponse.from_entity(order)


@router.patch(
    "/orders/{order_id}/assign",
    response_model=RelocationOrderResponse,
    tags=["relocation"],
)
def assign_order(
    order_id: str,
    payload: AssignOperatorRequest,
    use_case: Annotated[AssignRelocationOrder, Depends(get_assign_order_use_case)],
) -> RelocationOrderResponse:
    """Asigna un operador a una orden de recolocacion."""
    order = use_case.execute(order_id=order_id, operator_id=payload.operator_id)
    return RelocationOrderResponse.from_entity(order)


@router.post(
    "/orders/{order_id}/start",
    response_model=RelocationOrderResponse,
    tags=["relocation"],
)
def start_order(
    order_id: str,
    use_case: Annotated[StartRelocationOrder, Depends(get_start_order_use_case)],
    payload: StartRelocationRequest | None = None,
) -> RelocationOrderResponse:
    """Marca el inicio del traslado (PENDING | ASSIGNED -> IN_PROGRESS)."""
    order = use_case.execute(
        order_id=order_id,
        operator_id=payload.operator_id if payload is not None else None,
        notes=payload.notes if payload is not None else None,
    )
    return RelocationOrderResponse.from_entity(order)


@router.post(
    "/orders/{order_id}/complete",
    response_model=RelocationOrderResponse,
    tags=["relocation"],
)
def complete_order(
    order_id: str,
    use_case: Annotated[CompleteRelocationOrder, Depends(get_complete_order_use_case)],
    payload: CompleteRelocationRequest | None = None,
) -> RelocationOrderResponse:
    """Completa la orden y publica RelocationOrderCompleted."""
    order = use_case.execute(
        order_id=order_id,
        notes=payload.notes if payload is not None else None,
    )
    return RelocationOrderResponse.from_entity(order)


@router.post(
    "/orders/{order_id}/cancel",
    response_model=RelocationOrderResponse,
    tags=["relocation"],
)
def cancel_order(
    order_id: str,
    use_case: Annotated[CancelRelocationOrder, Depends(get_cancel_order_use_case)],
    payload: CancelRelocationRequest | None = None,
) -> RelocationOrderResponse:
    """Cancela una orden pendiente o asignada."""
    order = use_case.execute(
        order_id=order_id,
        notes=payload.notes if payload is not None else None,
    )
    return RelocationOrderResponse.from_entity(order)


@router.post(
    "/events",
    response_model=EventAckResponse,
    tags=["events"],
)
def handle_demand_hotspot_event(
    event: DomainEvent,
    use_case: Annotated[HandleDemandHotspotEvent, Depends(get_handle_hotspot_use_case)],
) -> EventAckResponse:
    """Procesa de forma idempotente un evento DemandHotspotDetected."""
    result = use_case.execute(event)
    return EventAckResponse(
        event_id=event.event_id,
        processed=result.processed,
        duplicate=result.duplicate,
        created_order_ids=result.created_order_ids,
    )
