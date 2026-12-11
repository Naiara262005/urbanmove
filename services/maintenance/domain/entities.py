"""Entidad principal MaintenanceOrder y reglas de ciclo de vida."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)
from services.maintenance.domain.exceptions import (
    InvalidBatteryLevelError,
    InvalidOrderTransitionError,
    MaintenanceDomainError,
)

_ACTIVE_STATUSES: frozenset[MaintenanceOrderStatus] = frozenset(
    {
        MaintenanceOrderStatus.OPEN,
        MaintenanceOrderStatus.WITHDRAWN,
        MaintenanceOrderStatus.IN_PROGRESS,
    }
)
_MIN_BATTERY = 0
_MAX_BATTERY = 100


@dataclass
class MaintenanceOrder:
    """Representa una orden de mantenimiento sobre un vehiculo de UrbanMove."""

    vehicle_id: str
    task_type: MaintenanceTaskType
    reason: str
    zone_id: str
    order_id: str = field(default_factory=lambda: str(uuid4()))
    status: MaintenanceOrderStatus = MaintenanceOrderStatus.OPEN
    assigned_technician: str | None = None
    notes: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None

    def __post_init__(self) -> None:
        self.order_id = self.order_id.strip()
        if not self.order_id:
            msg = "order_id must be a non-empty string"
            raise MaintenanceDomainError(msg)

        self.vehicle_id = self.vehicle_id.strip()
        if not self.vehicle_id:
            msg = "vehicle_id must be a non-empty string"
            raise MaintenanceDomainError(msg)

        self.reason = self.reason.strip()
        if not self.reason:
            msg = "reason must be a non-empty string"
            raise MaintenanceDomainError(msg)

        self.zone_id = self.zone_id.strip()
        if not self.zone_id:
            msg = "zone_id must be a non-empty string"
            raise MaintenanceDomainError(msg)

        if self.assigned_technician is not None:
            cleaned_tech = self.assigned_technician.strip()
            if not cleaned_tech:
                msg = "assigned_technician must not be empty when provided"
                raise MaintenanceDomainError(msg)
            self.assigned_technician = cleaned_tech

        self.created_at = self._ensure_utc(self.created_at, "created_at")
        self.updated_at = self._ensure_utc(self.updated_at, "updated_at")
        if self.completed_at is not None:
            self.completed_at = self._ensure_utc(self.completed_at, "completed_at")

    @staticmethod
    def _ensure_utc(value: datetime, field_name: str) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            msg = f"{field_name} must be timezone-aware (UTC)"
            raise MaintenanceDomainError(msg)
        return value.astimezone(UTC)

    @property
    def is_active(self) -> bool:
        """Indica si la orden sigue activa (bloquea nuevas ordenes del mismo vehiculo)."""
        return self.status in _ACTIVE_STATUSES

    def assign(self, technician_id: str, *, now: datetime | None = None) -> None:
        """Asigna un tecnico a una orden activa."""
        if not self.is_active:
            raise InvalidOrderTransitionError(self.status, self.status)
        cleaned = technician_id.strip()
        if not cleaned:
            msg = "technician_id must be a non-empty string"
            raise MaintenanceDomainError(msg)
        self.assigned_technician = cleaned
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)

    def withdraw(
        self,
        *,
        technician_id: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Marca el vehiculo como retirado de la via publica (OPEN -> WITHDRAWN)."""
        if self.status != MaintenanceOrderStatus.OPEN:
            raise InvalidOrderTransitionError(self.status, MaintenanceOrderStatus.WITHDRAWN)
        if technician_id is not None:
            cleaned = technician_id.strip()
            if not cleaned:
                msg = "technician_id must be a non-empty string"
                raise MaintenanceDomainError(msg)
            self.assigned_technician = cleaned
        self.status = MaintenanceOrderStatus.WITHDRAWN
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)

    def start_work(
        self,
        *,
        task_type: MaintenanceTaskType | None = None,
        technician_id: str | None = None,
        notes: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Inicia la tarea de recarga, reparacion o revision (WITHDRAWN -> IN_PROGRESS)."""
        if self.status != MaintenanceOrderStatus.WITHDRAWN:
            raise InvalidOrderTransitionError(self.status, MaintenanceOrderStatus.IN_PROGRESS)
        if task_type is not None:
            self.task_type = task_type
        if technician_id is not None:
            cleaned = technician_id.strip()
            if not cleaned:
                msg = "technician_id must be a non-empty string"
                raise MaintenanceDomainError(msg)
            self.assigned_technician = cleaned
        if notes is not None:
            self.notes = notes.strip() or None
        self.status = MaintenanceOrderStatus.IN_PROGRESS
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)

    def complete(
        self,
        *,
        zone_id: str | None = None,
        battery_level: int | None = None,
        notes: str | None = None,
        now: datetime | None = None,
    ) -> int:
        """Completa la orden y reincorpora el recurso al servicio.

        Returns:
            Nivel de bateria final validado para publicar en ``VehicleReturnedToService``.
        """
        if self.status not in {
            MaintenanceOrderStatus.WITHDRAWN,
            MaintenanceOrderStatus.IN_PROGRESS,
        }:
            raise InvalidOrderTransitionError(self.status, MaintenanceOrderStatus.COMPLETED)

        resolved_battery = _MAX_BATTERY if battery_level is None else battery_level
        if not _MIN_BATTERY <= resolved_battery <= _MAX_BATTERY:
            raise InvalidBatteryLevelError(resolved_battery)

        if zone_id is not None:
            cleaned_zone = zone_id.strip()
            if not cleaned_zone:
                msg = "zone_id must be a non-empty string"
                raise MaintenanceDomainError(msg)
            self.zone_id = cleaned_zone

        if notes is not None:
            self.notes = notes.strip() or None

        timestamp = (now or datetime.now(UTC)).astimezone(UTC)
        self.status = MaintenanceOrderStatus.COMPLETED
        self.updated_at = timestamp
        self.completed_at = timestamp
        return resolved_battery

    def cancel(self, *, notes: str | None = None, now: datetime | None = None) -> None:
        """Cancela una orden que aun esta abierta (OPEN -> CANCELLED)."""
        if self.status != MaintenanceOrderStatus.OPEN:
            raise InvalidOrderTransitionError(self.status, MaintenanceOrderStatus.CANCELLED)
        if notes is not None:
            self.notes = notes.strip() or None
        self.status = MaintenanceOrderStatus.CANCELLED
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)
