"""Entidad RelocationOrder y Value Objects de demanda/propuesta."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from services.relocation.domain.enums import RelocationOrderStatus, VehicleType
from services.relocation.domain.exceptions import (
    InvalidOrderTransitionError,
    InvalidRelocationRouteError,
    RelocationDomainError,
)


@dataclass(frozen=True)
class ZoneDemandSnapshot:
    """Instantanea de disponibilidad y demanda reciente en una zona."""

    zone_id: str
    available_vehicles: int
    recent_demand: int
    target_capacity: int | None = None

    def __post_init__(self) -> None:
        if not self.zone_id.strip():
            msg = "zone_id must be a non-empty string"
            raise RelocationDomainError(msg)
        if self.available_vehicles < 0:
            msg = "available_vehicles must be >= 0"
            raise RelocationDomainError(msg)
        if self.recent_demand < 0:
            msg = "recent_demand must be >= 0"
            raise RelocationDomainError(msg)
        if self.target_capacity is not None and self.target_capacity < 1:
            msg = "target_capacity must be >= 1 when provided"
            raise RelocationDomainError(msg)


@dataclass(frozen=True)
class RelocationProposal:
    """Propuesta generada por una estrategia de recolocacion."""

    source_zone_id: str
    target_zone_id: str
    vehicle_type: VehicleType
    quantity: int
    priority: int
    reason: str

    def __post_init__(self) -> None:
        if not self.source_zone_id.strip() or not self.target_zone_id.strip():
            msg = "source_zone_id and target_zone_id must be non-empty"
            raise InvalidRelocationRouteError(msg)
        if self.source_zone_id.strip() == self.target_zone_id.strip():
            msg = "source_zone_id and target_zone_id must be different"
            raise InvalidRelocationRouteError(msg)
        if self.quantity < 1:
            msg = "quantity must be >= 1"
            raise InvalidRelocationRouteError(msg)


@dataclass
class RelocationOrder:
    """Orden de recolocacion de vehiculos entre una zona origen y una zona destino."""

    source_zone_id: str
    target_zone_id: str
    vehicle_type: VehicleType
    quantity: int
    reason: str
    priority: int = 1
    order_id: str = field(default_factory=lambda: str(uuid4()))
    status: RelocationOrderStatus = RelocationOrderStatus.PENDING
    assigned_operator: str | None = None
    notes: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None

    def __post_init__(self) -> None:
        self.order_id = self.order_id.strip()
        if not self.order_id:
            msg = "order_id must be a non-empty string"
            raise RelocationDomainError(msg)

        self.source_zone_id = self.source_zone_id.strip()
        self.target_zone_id = self.target_zone_id.strip()
        if not self.source_zone_id or not self.target_zone_id:
            msg = "source_zone_id and target_zone_id must be non-empty strings"
            raise InvalidRelocationRouteError(msg)
        if self.source_zone_id == self.target_zone_id:
            msg = "source_zone_id and target_zone_id must be different"
            raise InvalidRelocationRouteError(msg)

        if self.quantity < 1:
            msg = "quantity must be >= 1"
            raise InvalidRelocationRouteError(msg)

        self.reason = self.reason.strip()
        if not self.reason:
            msg = "reason must be a non-empty string"
            raise RelocationDomainError(msg)

        if self.priority < 1:
            msg = "priority must be >= 1"
            raise RelocationDomainError(msg)

        if self.assigned_operator is not None:
            cleaned_op = self.assigned_operator.strip()
            if not cleaned_op:
                msg = "assigned_operator must not be empty when provided"
                raise RelocationDomainError(msg)
            self.assigned_operator = cleaned_op

        self.created_at = self._ensure_utc(self.created_at, "created_at")
        self.updated_at = self._ensure_utc(self.updated_at, "updated_at")
        if self.completed_at is not None:
            self.completed_at = self._ensure_utc(self.completed_at, "completed_at")

    @staticmethod
    def _ensure_utc(value: datetime, field_name: str) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            msg = f"{field_name} must be timezone-aware (UTC)"
            raise RelocationDomainError(msg)
        return value.astimezone(UTC)

    def assign(self, operator_id: str, *, now: datetime | None = None) -> None:
        """Asigna un operador a una orden pendiente o ya asignada."""
        if self.status not in {
            RelocationOrderStatus.PENDING,
            RelocationOrderStatus.ASSIGNED,
        }:
            raise InvalidOrderTransitionError(self.status, RelocationOrderStatus.ASSIGNED)
        cleaned = operator_id.strip()
        if not cleaned:
            msg = "operator_id must be a non-empty string"
            raise RelocationDomainError(msg)
        self.assigned_operator = cleaned
        self.status = RelocationOrderStatus.ASSIGNED
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)

    def start(
        self,
        *,
        operator_id: str | None = None,
        notes: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Inicia la ejecucion del traslado (PENDING | ASSIGNED -> IN_PROGRESS)."""
        if self.status not in {
            RelocationOrderStatus.PENDING,
            RelocationOrderStatus.ASSIGNED,
        }:
            raise InvalidOrderTransitionError(self.status, RelocationOrderStatus.IN_PROGRESS)
        if operator_id is not None:
            cleaned = operator_id.strip()
            if not cleaned:
                msg = "operator_id must be a non-empty string"
                raise RelocationDomainError(msg)
            self.assigned_operator = cleaned
        if notes is not None:
            self.notes = notes.strip() or None
        self.status = RelocationOrderStatus.IN_PROGRESS
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)

    def complete(self, *, notes: str | None = None, now: datetime | None = None) -> None:
        """Marca la recolocacion como completada (IN_PROGRESS -> COMPLETED)."""
        if self.status != RelocationOrderStatus.IN_PROGRESS:
            raise InvalidOrderTransitionError(self.status, RelocationOrderStatus.COMPLETED)
        if notes is not None:
            self.notes = notes.strip() or None
        timestamp = (now or datetime.now(UTC)).astimezone(UTC)
        self.status = RelocationOrderStatus.COMPLETED
        self.updated_at = timestamp
        self.completed_at = timestamp

    def cancel(self, *, notes: str | None = None, now: datetime | None = None) -> None:
        """Cancela una orden pendiente o asignada (PENDING | ASSIGNED -> CANCELLED)."""
        if self.status not in {
            RelocationOrderStatus.PENDING,
            RelocationOrderStatus.ASSIGNED,
        }:
            raise InvalidOrderTransitionError(self.status, RelocationOrderStatus.CANCELLED)
        if notes is not None:
            self.notes = notes.strip() or None
        self.status = RelocationOrderStatus.CANCELLED
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)
