"""Enumeraciones del dominio de ordenes de mantenimiento."""

from enum import StrEnum


class MaintenanceTaskType(StrEnum):
    """Tipos de tarea soportados por el equipo de mantenimiento."""

    RECHARGE = "RECHARGE"
    REPAIR = "REPAIR"
    INSPECTION = "INSPECTION"


class MaintenanceOrderStatus(StrEnum):
    """Ciclo de vida de una orden de mantenimiento."""

    OPEN = "OPEN"
    WITHDRAWN = "WITHDRAWN"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
