"""Endpoints FastAPI del microservicio availability (cero logica de negocio)."""

from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from services.availability.api.dependencies import (
    get_get_vehicle_use_case,
    get_handle_event_use_case,
    get_list_vehicles_use_case,
    get_register_use_case,
    get_transition_state_use_case,
    get_update_battery_use_case,
)
from services.availability.api.schemas import (
    AvailabilityMetricsResponse,
    EventAckResponse,
    HealthResponse,
    RegisterVehicleRequest,
    TransitionStateRequest,
    UpdateBatteryRequest,
    VehicleAvailabilityResponse,
)
from services.availability.application.use_cases import (
    GetVehicleAvailability,
    HandleLifecycleEvent,
    ListAvailableVehicles,
    RegisterVehicleAvailability,
    TransitionVehicleState,
    UpdateVehicleBattery,
)
from services.availability.domain.enums import VehicleState, VehicleType
from shared.events import DomainEvent

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Devuelve el estado de salud del microservicio."""
    return HealthResponse()


@router.get("/metrics", response_model=AvailabilityMetricsResponse, tags=["observability"])
def get_metrics(
    use_case: Annotated[ListAvailableVehicles, Depends(get_list_vehicles_use_case)],
) -> AvailabilityMetricsResponse:
    """Expone metricas basicas de recursos por estado y por zona."""
    vehicles = use_case.execute(status=None)
    status_counts = Counter(vehicle.status.value for vehicle in vehicles)
    zone_counts = Counter(vehicle.zone_id for vehicle in vehicles)
    return AvailabilityMetricsResponse(
        total_vehicles=len(vehicles),
        by_status=dict(sorted(status_counts.items())),
        by_zone=dict(sorted(zone_counts.items())),
    )


@router.post(
    "/vehicles",
    response_model=VehicleAvailabilityResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["availability"],
)
def register_vehicle(
    payload: RegisterVehicleRequest,
    use_case: Annotated[RegisterVehicleAvailability, Depends(get_register_use_case)],
) -> VehicleAvailabilityResponse:
    """Registra un vehiculo en el catalogo de disponibilidad."""
    vehicle = use_case.execute(
        vehicle_id=payload.vehicle_id,
        vehicle_type=payload.vehicle_type,
        zone_id=payload.zone_id,
        battery_level=payload.battery_level,
        status=payload.status,
    )
    return VehicleAvailabilityResponse.from_entity(vehicle)


@router.get(
    "/vehicles",
    response_model=list[VehicleAvailabilityResponse],
    tags=["availability"],
)
def list_vehicles(
    use_case: Annotated[ListAvailableVehicles, Depends(get_list_vehicles_use_case)],
    zone_id: Annotated[str | None, Query()] = None,
    vehicle_status: Annotated[VehicleState | None, Query(alias="status")] = None,
    vehicle_type: Annotated[VehicleType | None, Query()] = None,
) -> list[VehicleAvailabilityResponse]:
    """Lista vehiculos filtrando opcionalmente por zona, estado y tipo."""
    vehicles = use_case.execute(
        zone_id=zone_id,
        status=vehicle_status,
        vehicle_type=vehicle_type,
    )
    return [VehicleAvailabilityResponse.from_entity(vehicle) for vehicle in vehicles]


@router.get(
    "/vehicles/{vehicle_id}",
    response_model=VehicleAvailabilityResponse,
    tags=["availability"],
)
def get_vehicle(
    vehicle_id: str,
    use_case: Annotated[GetVehicleAvailability, Depends(get_get_vehicle_use_case)],
) -> VehicleAvailabilityResponse:
    """Consulta el estado actual de disponibilidad de un vehiculo."""
    vehicle = use_case.execute(vehicle_id)
    return VehicleAvailabilityResponse.from_entity(vehicle)


@router.patch(
    "/vehicles/{vehicle_id}/state",
    response_model=VehicleAvailabilityResponse,
    tags=["availability"],
)
def transition_vehicle_state(
    vehicle_id: str,
    payload: TransitionStateRequest,
    use_case: Annotated[TransitionVehicleState, Depends(get_transition_state_use_case)],
) -> VehicleAvailabilityResponse:
    """Aplica una transicion de estado validada por el State Pattern."""
    vehicle = use_case.execute(
        vehicle_id=vehicle_id,
        target_state=payload.target_state,
        zone_id=payload.zone_id,
    )
    return VehicleAvailabilityResponse.from_entity(vehicle)


@router.patch(
    "/vehicles/{vehicle_id}/battery",
    response_model=VehicleAvailabilityResponse,
    tags=["availability"],
)
def update_vehicle_battery(
    vehicle_id: str,
    payload: UpdateBatteryRequest,
    use_case: Annotated[UpdateVehicleBattery, Depends(get_update_battery_use_case)],
) -> VehicleAvailabilityResponse:
    """Actualiza el nivel de bateria y emite VehicleBatteryLow si cruza el umbral."""
    vehicle = use_case.execute(
        vehicle_id=vehicle_id,
        battery_level=payload.battery_level,
    )
    return VehicleAvailabilityResponse.from_entity(vehicle)


@router.post(
    "/events",
    response_model=EventAckResponse,
    tags=["events"],
)
def handle_lifecycle_event(
    event: DomainEvent,
    use_case: Annotated[HandleLifecycleEvent, Depends(get_handle_event_use_case)],
) -> EventAckResponse:
    """Recibe y procesa de forma idempotente un evento de ciclo de vida."""
    processed = use_case.execute(event)
    return EventAckResponse(event_id=event.event_id, processed=processed)
