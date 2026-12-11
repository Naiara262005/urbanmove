"""Entidad principal del dominio de inventario de recursos."""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from services.inventory.domain.enums import AdministrativeStatus, VehicleType
from services.inventory.domain.exceptions import (
    InvalidZoneError,
    InventoryDomainError,
    VehicleAlreadyDecommissionedError,
)


@dataclass
class VehicleAsset:
    """Representa un activo fisico (bicicleta o patinete) registrado en inventario."""

    vehicle_id: str
    vehicle_type: VehicleType
    model: str
    purchase_date: date
    zone_id: str
    administrative_status: AdministrativeStatus = AdministrativeStatus.ACTIVE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        self.vehicle_id = self.vehicle_id.strip()
        if not self.vehicle_id:
            msg = "vehicle_id must be a non-empty string"
            raise InventoryDomainError(msg)

        self.model = self.model.strip()
        if not self.model:
            msg = "model must be a non-empty string"
            raise InventoryDomainError(msg)

        self.zone_id = self.zone_id.strip()
        if not self.zone_id:
            raise InvalidZoneError(self.zone_id)

        self.created_at = self._ensure_utc(self.created_at, "created_at")
        self.updated_at = self._ensure_utc(self.updated_at, "updated_at")

    @staticmethod
    def _ensure_utc(value: datetime, field_name: str) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            msg = f"{field_name} must be timezone-aware (UTC)"
            raise InventoryDomainError(msg)
        return value.astimezone(UTC)

    def update_administrative_status(
        self,
        target_status: AdministrativeStatus,
        *,
        now: datetime | None = None,
    ) -> bool:
        """Actualiza el estado administrativo del activo.

        Returns:
            True si el activo acaba de pasar a ``DECOMMISSIONED``;
            False en caso contrario.
        """
        if self.administrative_status == AdministrativeStatus.DECOMMISSIONED:
            raise VehicleAlreadyDecommissionedError(self.vehicle_id)

        self.administrative_status = target_status
        self.updated_at = (now or datetime.now(UTC)).astimezone(UTC)
        return target_status == AdministrativeStatus.DECOMMISSIONED
