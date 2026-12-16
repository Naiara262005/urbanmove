"""DTOs Pydantic v2 para peticiones y respuestas de la API relocation."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from services.relocation.domain.entities import RelocationOrder
from services.relocation.domain.enums import (
    RelocationOrderStatus,
    RelocationStrategyName,
    VehicleType,
)


class HealthResponse(BaseModel):
    """Respuesta estandar del endpoint GET /health."""

    model_config = ConfigDict(frozen=True)

    status: str = "ok"
    service: str = "relocation"


class CreateRelocationOrderRequest(BaseModel):
    """Payload para crear manualmente una orden de recolocacion."""

    source_zone_id: str = Field(min_length=1)
    target_zone_id: str = Field(min_length=1)
    vehicle_type: VehicleType
    quantity: int = Field(ge=1)
    reason: str = Field(min_length=1)
    priority: int = Field(default=1, ge=1)
    assigned_operator: str | None = Field(default=None, min_length=1)
    notes: str | None = None


class ZoneDemandSnapshotRequest(BaseModel):
    """Indicadores de demanda y disponibilidad de una zona para el Strategy Pattern."""

    zone_id: str = Field(min_length=1)
    available_vehicles: int = Field(ge=0)
    recent_demand: int = Field(ge=0)
    target_capacity: int | None = Field(default=None, ge=1)


class PlanRelocationsRequest(BaseModel):
    """Payload para calcular y crear ordenes de recolocacion a partir de demanda."""

    vehicle_type: VehicleType
    strategy: RelocationStrategyName = RelocationStrategyName.THRESHOLD_DEMAND
    zones: list[ZoneDemandSnapshotRequest] = Field(min_length=2)


class AssignOperatorRequest(BaseModel):
    """Payload para asignar un operador a una orden de recolocacion."""

    operator_id: str = Field(min_length=1)


class StartRelocationRequest(BaseModel):
    """Payload opcional al iniciar el traslado."""

    operator_id: str | None = Field(default=None, min_length=1)
    notes: str | None = None


class CompleteRelocationRequest(BaseModel):
    """Payload opcional al completar la orden de recolocacion."""

    notes: str | None = None


class CancelRelocationRequest(BaseModel):
    """Payload opcional al cancelar una orden de recolocacion."""

    notes: str | None = None


class RelocationOrderResponse(BaseModel):
    """Representacion publica de una orden de recolocacion."""

    model_config = ConfigDict(frozen=True)

    order_id: str
    source_zone_id: str
    target_zone_id: str
    vehicle_type: VehicleType
    quantity: int
    reason: str
    priority: int
    status: RelocationOrderStatus
    assigned_operator: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None

    @classmethod
    def from_entity(cls, entity: RelocationOrder) -> "RelocationOrderResponse":
        """Mapea la entidad de dominio al DTO de respuesta HTTP."""
        return cls(
            order_id=entity.order_id,
            source_zone_id=entity.source_zone_id,
            target_zone_id=entity.target_zone_id,
            vehicle_type=entity.vehicle_type,
            quantity=entity.quantity,
            reason=entity.reason,
            priority=entity.priority,
            status=entity.status,
            assigned_operator=entity.assigned_operator,
            notes=entity.notes,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            completed_at=entity.completed_at,
        )


class EventAckResponse(BaseModel):
    """Respuesta del procesamiento idempotente de eventos en POST /events."""

    model_config = ConfigDict(frozen=True)

    event_id: UUID
    processed: bool
    duplicate: bool
    created_order_ids: list[str]


class RelocationMetricsResponse(BaseModel):
    """Metricas operacionales agregadas de ordenes de recolocacion."""

    model_config = ConfigDict(frozen=True)

    service: str = "relocation"
    total_orders: int
    by_status: dict[str, int]
    total_vehicles_relocated: int
