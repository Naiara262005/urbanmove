"""Excepciones de negocio del microservicio maintenance."""

from services.maintenance.domain.enums import MaintenanceOrderStatus


class MaintenanceDomainError(Exception):
    """Excepcion base del dominio de mantenimiento."""


class OrderNotFoundError(MaintenanceDomainError):
    """Se lanza cuando la orden de mantenimiento solicitada no existe."""

    def __init__(self, order_id: str) -> None:
        self.order_id = order_id
        super().__init__(f"Maintenance order '{order_id}' was not found")


class ActiveOrderAlreadyExistsError(MaintenanceDomainError):
    """Se lanza si ya existe una orden de mantenimiento activa para el vehiculo."""

    def __init__(self, vehicle_id: str) -> None:
        self.vehicle_id = vehicle_id
        super().__init__(f"Vehicle '{vehicle_id}' already has an active maintenance order")


class InvalidOrderTransitionError(MaintenanceDomainError):
    """Se lanza al intentar una transicion invalida en el estado de la orden."""

    def __init__(
        self,
        current_status: MaintenanceOrderStatus,
        target_status: MaintenanceOrderStatus,
    ) -> None:
        self.current_status = current_status
        self.target_status = target_status
        super().__init__(
            f"Invalid maintenance order transition from "
            f"{current_status.value} to {target_status.value}"
        )


class InvalidBatteryLevelError(MaintenanceDomainError):
    """Se lanza cuando el nivel de bateria reportado al completar esta fuera de [0, 100]."""

    def __init__(self, battery_level: int) -> None:
        self.battery_level = battery_level
        super().__init__(f"battery_level must be between 0 and 100, got {battery_level}")
