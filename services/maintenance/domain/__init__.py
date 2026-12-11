"""Capa de dominio del microservicio maintenance (sin dependencias externas)."""

from services.maintenance.domain.entities import MaintenanceOrder
from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)
from services.maintenance.domain.exceptions import (
    ActiveOrderAlreadyExistsError,
    InvalidBatteryLevelError,
    InvalidOrderTransitionError,
    MaintenanceDomainError,
    OrderNotFoundError,
)

__all__ = [
    "ActiveOrderAlreadyExistsError",
    "InvalidBatteryLevelError",
    "InvalidOrderTransitionError",
    "MaintenanceDomainError",
    "MaintenanceOrder",
    "MaintenanceOrderStatus",
    "MaintenanceTaskType",
    "OrderNotFoundError",
]
