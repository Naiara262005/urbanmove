"""DTOs Pydantic v2 para peticiones y respuestas de la API maintenance."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from services.maintenance.domain.entities import MaintenanceOrder
from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)


class HealthResponse(BaseModel):
    """Respuesta estandar del endpoint GET /health."""

    model_config = ConfigDict(frozen=True)

    status: str = "ok"
    service: str = "maintenance"


class CreateOrderRequest(BaseModel):
    """Payload para abrir una orden de mantenimiento."""

    vehicle_id: str = Field(min_length=1)
    task_type: MaintenanceTaskType
    reason: str = Field(min_length=1)
    zone_id: str = Field(min_length=1)
    assigned_technician: str | None = Field(default=None, min_length=1)
    notes: str | None = None


class AssignOrderRequest(BaseModel):
    """Payload para asignar un tecnico a una orden."""

    technician_id: str = Field(min_length=1)


class WithdrawOrderRequest(BaseModel):
    """Payload opcional al retirar el vehiculo de la via publica."""

    technician_id: str | None = Field(default=None, min_length=1)


class StartWorkRequest(BaseModel):
    """Payload opcional al iniciar recarga, reparacion o revision."""

    task_type: MaintenanceTaskType | None = None
    technician_id: str | None = Field(default=None, min_length=1)
    notes: str | None = None


class CompleteOrderRequest(BaseModel):
    """Payload opcional al completar la orden y reincorporar el vehiculo."""

    zone_id: str | None = Field(default=None, min_length=1)
    battery_level: int | None = Field(default=None, ge=0, le=100)
    notes: str | None = None


class CancelOrderRequest(BaseModel):
    """Payload opcional al cancelar una orden abierta."""

    notes: str | None = None


class MaintenanceOrderResponse(BaseModel):
    """Representacion publica de una orden de mantenimiento."""

    model_config = ConfigDict(frozen=True)

    order_id: str
    vehicle_id: str
    task_type: MaintenanceTaskType
    reason: str
    zone_id: str
    status: MaintenanceOrderStatus
    assigned_technician: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None

    @classmethod
    def from_entity(cls, entity: MaintenanceOrder) -> "MaintenanceOrderResponse":
        """Mapea la entidad de dominio al DTO de respuesta HTTP."""
        return cls(
            order_id=entity.order_id,
            vehicle_id=entity.vehicle_id,
            task_type=entity.task_type,
            reason=entity.reason,
            zone_id=entity.zone_id,
            status=entity.status,
            assigned_technician=entity.assigned_technician,
            notes=entity.notes,
            created_at=entity.created_at,
            updated_at=entity.updated_at,
            completed_at=entity.completed_at,
        )


class MaintenanceMetricsResponse(BaseModel):
    """Metricas operacionales agregadas de ordenes de mantenimiento."""

    model_config = ConfigDict(frozen=True)

    service: str = "maintenance"
    total_orders: int
    by_status: dict[str, int]
    by_task_type: dict[str, int]
