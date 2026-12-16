"""Capa de dominio del microservicio relocation (sin dependencias externas)."""

from services.relocation.domain.entities import (
    RelocationOrder,
    RelocationProposal,
    ZoneDemandSnapshot,
)
from services.relocation.domain.enums import (
    RelocationOrderStatus,
    RelocationStrategyName,
    VehicleType,
)
from services.relocation.domain.exceptions import (
    DuplicateOrderError,
    InvalidOrderTransitionError,
    InvalidRelocationRouteError,
    OrderNotFoundError,
    RelocationDomainError,
)
from services.relocation.domain.strategies import (
    ProportionalDeficitStrategy,
    RelocationStrategy,
    ThresholdDemandStrategy,
    get_relocation_strategy,
)

__all__ = [
    "DuplicateOrderError",
    "InvalidOrderTransitionError",
    "InvalidRelocationRouteError",
    "OrderNotFoundError",
    "ProportionalDeficitStrategy",
    "RelocationDomainError",
    "RelocationOrder",
    "RelocationOrderStatus",
    "RelocationProposal",
    "RelocationStrategy",
    "RelocationStrategyName",
    "ThresholdDemandStrategy",
    "VehicleType",
    "ZoneDemandSnapshot",
    "get_relocation_strategy",
]
