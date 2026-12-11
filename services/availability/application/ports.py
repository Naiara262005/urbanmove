"""Puertos (Protocols) de la capa de aplicacion de availability."""

from typing import Protocol

from services.availability.domain.entities import VehicleAvailability
from services.availability.domain.enums import VehicleState, VehicleType


class AvailabilityRepository(Protocol):
    """Puerto de persistencia para el estado de disponibilidad de vehiculos."""

    def save(self, vehicle: VehicleAvailability) -> None:
        """Inserta o actualiza el estado de un vehiculo."""
        ...

    def get_by_id(self, vehicle_id: str) -> VehicleAvailability | None:
        """Devuelve el vehiculo por su identificador o None si no existe."""
        ...

    def list_vehicles(
        self,
        *,
        zone_id: str | None = None,
        status: VehicleState | None = None,
        vehicle_type: VehicleType | None = None,
    ) -> list[VehicleAvailability]:
        """Lista vehiculos aplicando filtros opcionales de zona, estado y tipo."""
        ...
