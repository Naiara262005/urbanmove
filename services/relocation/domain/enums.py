"""Enumeraciones del dominio de recolocacion entre zonas."""

from enum import StrEnum


class RelocationOrderStatus(StrEnum):
    """Ciclo de vida de una orden de recolocacion."""

    PENDING = "PENDING"
    ASSIGNED = "ASSIGNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class VehicleType(StrEnum):
    """Tipos de recurso de movilidad recolocables."""

    BICYCLE = "BICYCLE"
    SCOOTER = "SCOOTER"


class RelocationStrategyName(StrEnum):
    """Estrategias disponibles del Strategy Pattern para proponer recolocaciones."""

    THRESHOLD_DEMAND = "THRESHOLD_DEMAND"
    PROPORTIONAL_DEFICIT = "PROPORTIONAL_DEFICIT"
