"""DTOs Pydantic v2 para peticiones y respuestas de la API inventory."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from services.inventory.domain.entities import VehicleAsset
from services.inventory.domain.enums import AdministrativeStatus, VehicleType


class HealthResponse(BaseModel):
    """Respuesta estandar del endpoint GET /health."""

    model_config = ConfigDict(frozen=True)

    status: str = "ok"
    service: str = "inventory"


class RegisterVehicleAssetRequest(BaseModel):
    """Payload para registrar la compra o incorporacion de un activo."""

    vehicle_id: str = Field(min_length=1)
    vehicle_type: VehicleType
    model: str = Field(min_length=1)
    purchase_date: date
    zone_id: str = Field(min_length=1)
    administrative_status: AdministrativeStatus = AdministrativeStatus.ACTIVE


class UpdateAdministrativeStatusRequest(BaseModel):
    """Payload para actualizar el estado administrativo de un activo."""

    administrative_status: AdministrativeStatus


class VehicleAssetResponse(BaseModel):
    """Representacion publica de un activo del inventario."""

    model_config = ConfigDict(frozen=True)

    vehicle_id: str
    vehicle_type: VehicleType
    model: str
    purchase_date: date
    zone_id: str
    administrative_status: AdministrativeStatus
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, entity: VehicleAsset) -> "VehicleAssetResponse":
        """Mapea la entidad de dominio al DTO de respuesta HTTP."""
        return cls(
            vehicle_id=entity.vehicle_id,
            vehicle_type=entity.vehicle_type,
            model=entity.model,
            purchase_date=entity.purchase_date,
            zone_id=entity.zone_id,
            administrative_status=entity.administrative_status,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
        )
