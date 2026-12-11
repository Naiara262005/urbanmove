"""Entidad principal del dominio de disponibilidad."""

from dataclasses import dataclass, field
from datetime import UTC, datetime

from services.availability.domain.enums import VehicleState, VehicleType
from services.availability.domain.exceptions import (
    AvailabilityDomainError,
    InvalidBatteryLevelError,
    InvalidZoneError,
)
from services.availability.domain.states import get_state_handler

_MIN_BATTERY = 0
_MAX_BATTERY = 100


@dataclass
class VehicleAvailability:
    """Representa el estado operativo, zona y bateria de un vehiculo."""

    vehicle_id: str
    vehicle_type: VehicleType
    zone_id: str
    status: VehicleState = VehicleState.AVAILABLE
    battery_level: int = _MAX_BATTERY
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.vehicle_id = self.vehicle_id.strip()
        if not self.vehicle_id:
            msg = "vehicle_id must be a non-empty string"
            raise AvailabilityDomainError(msg)

        self.zone_id = self.zone_id.strip()
        if not self.zone_id:
            raise InvalidZoneError(self.zone_id)

        self._validate_battery_level(self.battery_level)

        if self.updated_at.tzinfo is None or self.updated_at.utcoffset() is None:
            msg = "updated_at must be timezone-aware (UTC)"
            raise AvailabilityDomainError(msg)
        self.updated_at = self.updated_at.astimezone(UTC)

    @staticmethod
    def _validate_battery_level(battery_level: int) -> None:
        if not _MIN_BATTERY <= battery_level <= _MAX_BATTERY:
            raise InvalidBatteryLevelError(battery_level)

    @property
    def is_reservable(self) -> bool:
        """Indica si el vehiculo puede ser reservado actualmente."""
        return get_state_handler(self.status).is_reservable()

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        """Estados destino validos desde el estado actual."""
        return get_state_handler(self.status).allowed_transitions

    def transition_to(
        self,
        target_state: VehicleState,
        *,
        zone_id: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Valida y aplica una transicion de estado delegando en el State Pattern."""
        handler = get_state_handler(self.status)
        handler.validate_transition(target_state)

        if zone_id is not None:
            normalized_zone = zone_id.strip()
            if not normalized_zone:
                raise InvalidZoneError(zone_id)
            self.zone_id = normalized_zone

        self.status = target_state
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)

    def update_battery(
        self,
        battery_level: int,
        *,
        low_battery_threshold: int = 20,
        now: datetime | None = None,
    ) -> bool:
        """Actualiza el nivel de bateria y transiciona a LOW_BATTERY si procede.

        Returns:
            True si la actualizacion provoco una transicion a ``LOW_BATTERY``;
            False en caso contrario.
        """
        self._validate_battery_level(battery_level)
        timestamp = (now or datetime.now(UTC)).astimezone(UTC)
        self.battery_level = battery_level
        self.updated_at = timestamp

        handler = get_state_handler(self.status)
        if battery_level <= low_battery_threshold and handler.can_transition_to(
            VehicleState.LOW_BATTERY
        ):
            self.status = VehicleState.LOW_BATTERY
            return True
        return False
