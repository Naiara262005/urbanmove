"""DTOs Pydantic v2 para las 7 operaciones de la App de Mantenimiento."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    """Respuesta estandar de GET /health."""

    model_config = ConfigDict(frozen=True)

    status: str = "ok"
    service: str = "maintenance-app"


class RegisterVehiclePurchaseRequest(BaseModel):
    """Formulario de compra/incorporacion de un nuevo recurso."""

    vehicle_id: str = Field(min_length=1)
    vehicle_type: Literal["BICYCLE", "SCOOTER"]
    model: str = Field(min_length=1)
    purchase_date: date
    zone_id: str = Field(min_length=1)
    administrative_status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"


class CreateMaintenanceOrderRequest(BaseModel):
    """Formulario para crear una orden de recarga, reparacion o revision."""

    vehicle_id: str = Field(min_length=1)
    task_type: Literal["RECHARGE", "REPAIR", "INSPECTION"]
    reason: str = Field(min_length=1)
    zone_id: str = Field(min_length=1)
    assigned_technician: str | None = Field(default=None, min_length=1)
    notes: str | None = None


class AssignTechnicianRequest(BaseModel):
    """Asignacion de tecnico a una orden de mantenimiento."""

    technician_id: str = Field(min_length=1)


class WithdrawOrderRequest(BaseModel):
    """Payload opcional al retirar el vehiculo de la via publica."""

    technician_id: str | None = Field(default=None, min_length=1)


class StartMaintenanceRequest(BaseModel):
    """Payload opcional al iniciar una tarea de mantenimiento."""

    task_type: Literal["RECHARGE", "REPAIR", "INSPECTION"] | None = None
    technician_id: str | None = Field(default=None, min_length=1)
    notes: str | None = None


class CompleteMaintenanceRequest(BaseModel):
    """Payload opcional al completar mantenimiento y devolver el vehiculo al servicio."""

    zone_id: str | None = Field(default=None, min_length=1)
    battery_level: int | None = Field(default=100, ge=0, le=100)
    notes: str | None = None


class AssignOperatorRequest(BaseModel):
    """Asignacion de operario a una orden de recolocacion."""

    operator_id: str = Field(min_length=1)


class StartRelocationRequest(BaseModel):
    """Payload opcional al iniciar una orden de recolocacion."""

    operator_id: str | None = Field(default=None, min_length=1)
    notes: str | None = None


class CompleteRelocationRequest(BaseModel):
    """Payload opcional al completar una orden de recolocacion."""

    notes: str | None = None
