"""Endpoints FastAPI del microservicio inventory (cero logica de negocio)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from services.inventory.api.dependencies import (
    get_get_asset_use_case,
    get_list_assets_use_case,
    get_register_use_case,
    get_update_status_use_case,
)
from services.inventory.api.schemas import (
    HealthResponse,
    RegisterVehicleAssetRequest,
    UpdateAdministrativeStatusRequest,
    VehicleAssetResponse,
)
from services.inventory.application.use_cases import (
    GetVehicleAsset,
    ListVehicleAssets,
    RegisterVehicleAsset,
    UpdateAdministrativeStatus,
)
from services.inventory.domain.enums import AdministrativeStatus, VehicleType

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Devuelve el estado de salud del microservicio."""
    return HealthResponse()


@router.post(
    "/vehicles",
    response_model=VehicleAssetResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["inventory"],
)
def register_vehicle_asset(
    payload: RegisterVehicleAssetRequest,
    use_case: Annotated[RegisterVehicleAsset, Depends(get_register_use_case)],
) -> VehicleAssetResponse:
    """Registra la compra/incorporacion de un activo y publica VehiclePurchased."""
    asset = use_case.execute(
        vehicle_id=payload.vehicle_id,
        vehicle_type=payload.vehicle_type,
        model=payload.model,
        purchase_date=payload.purchase_date,
        zone_id=payload.zone_id,
        administrative_status=payload.administrative_status,
    )
    return VehicleAssetResponse.from_entity(asset)


@router.get(
    "/vehicles",
    response_model=list[VehicleAssetResponse],
    tags=["inventory"],
)
def list_vehicle_assets(
    use_case: Annotated[ListVehicleAssets, Depends(get_list_assets_use_case)],
    zone_id: Annotated[str | None, Query()] = None,
    vehicle_type: Annotated[VehicleType | None, Query()] = None,
    administrative_status: Annotated[AdministrativeStatus | None, Query()] = None,
) -> list[VehicleAssetResponse]:
    """Lista activos filtrando opcionalmente por zona, tipo y estado administrativo."""
    assets = use_case.execute(
        zone_id=zone_id,
        vehicle_type=vehicle_type,
        administrative_status=administrative_status,
    )
    return [VehicleAssetResponse.from_entity(asset) for asset in assets]


@router.get(
    "/vehicles/{vehicle_id}",
    response_model=VehicleAssetResponse,
    tags=["inventory"],
)
def get_vehicle_asset(
    vehicle_id: str,
    use_case: Annotated[GetVehicleAsset, Depends(get_get_asset_use_case)],
) -> VehicleAssetResponse:
    """Consulta un activo del inventario por su identificador."""
    asset = use_case.execute(vehicle_id)
    return VehicleAssetResponse.from_entity(asset)


@router.patch(
    "/vehicles/{vehicle_id}/status",
    response_model=VehicleAssetResponse,
    tags=["inventory"],
)
def update_administrative_status(
    vehicle_id: str,
    payload: UpdateAdministrativeStatusRequest,
    use_case: Annotated[UpdateAdministrativeStatus, Depends(get_update_status_use_case)],
) -> VehicleAssetResponse:
    """Actualiza el estado administrativo de un activo (publica VehicleRetired en baja)."""
    asset = use_case.execute(
        vehicle_id=vehicle_id,
        administrative_status=payload.administrative_status,
    )
    return VehicleAssetResponse.from_entity(asset)
