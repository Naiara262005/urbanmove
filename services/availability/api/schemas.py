"""DTOs Pydantic v2 para peticiones y respuestas de la API availability."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from services.availability.domain.entities import VehicleAvailability
from services.availability.domain.enums import VehicleState, VehicleType


class HealthResponse(BaseModel):
    """Respuesta estandar del endpoint GET /health."""

    model_config = ConfigDict(frozen=True)

    status: str = "ok"
    service: str = "availability"


class RegisterVehicleRequest(BaseModel):
    """Payload para dar de alta un vehiculo en disponibilidad."""

    vehicle_id: str = Field(min_length=1)
    vehicle_type: VehicleType
    zone_id: str = Field(min_length=1)
    battery_level: int = Field(default=100, ge=0, le=100)
    status: VehicleState = VehicleState.AVAILABLE


class TransitionStateRequest(BaseModel):
    """Payload para solicitar una transicion de estado validada."""

    target_state: VehicleState
    zone_id: str | None = Field(default=None, min_length=1)


class UpdateBatteryRequest(BaseModel):
    """Payload para reportar actualizacion de bateria de un vehiculo."""

    battery_level: int = Field(ge=0, le=100)


class VehicleAvailabilityResponse(BaseModel):
    """Representacion publica del estado operativo de un vehiculo."""

    model_config = ConfigDict(frozen=True)

    vehicle_id: str
    vehicle_type: VehicleType
    zone_id: str
    status: VehicleState
    battery_level: int
    is_reservable: bool
    allowed_transitions: list[VehicleState]
    updated_at: datetime

    @classmethod
    def from_entity(cls, entity: VehicleAvailability) -> "VehicleAvailabilityResponse":
        """Mapea la entidad de dominio al DTO de respuesta HTTP."""
        return cls(
            vehicle_id=entity.vehicle_id,
            vehicle_type=entity.vehicle_type,
            zone_id=entity.zone_id,
            status=entity.status,
            battery_level=entity.battery_level,
            is_reservable=entity.is_reservable,
            allowed_transitions=sorted(entity.allowed_transitions, key=lambda item: item.value),
            updated_at=entity.updated_at,
        )


class EventAckResponse(BaseModel):
    """Confirmacion del procesamiento idempotente de un evento de dominio."""

    model_config = ConfigDict(frozen=True)

    event_id: UUID
    processed: bool


class AvailabilityMetricsResponse(BaseModel):
    """Metricas operacionales agregadas de disponibilidad de flota."""

    model_config = ConfigDict(frozen=True)

    service: str = "availability"
    total_vehicles: int
    by_status: dict[str, int]
    by_zone: dict[str, int]
