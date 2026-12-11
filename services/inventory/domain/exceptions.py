"""Excepciones de negocio del microservicio inventory."""


class InventoryDomainError(Exception):
    """Excepcion base del dominio de inventario."""


class VehicleNotFoundError(InventoryDomainError):
    """Se lanza cuando el activo solicitado no existe en inventario."""

    def __init__(self, vehicle_id: str) -> None:
        self.vehicle_id = vehicle_id
        super().__init__(f"Vehicle asset '{vehicle_id}' was not found")


class VehicleAlreadyExistsError(InventoryDomainError):
    """Se lanza al intentar registrar un activo cuyo identificador ya existe."""

    def __init__(self, vehicle_id: str) -> None:
        self.vehicle_id = vehicle_id
        super().__init__(f"Vehicle asset '{vehicle_id}' already exists")


class VehicleAlreadyDecommissionedError(InventoryDomainError):
    """Se lanza al intentar modificar un activo ya dado de baja definitiva."""

    def __init__(self, vehicle_id: str) -> None:
        self.vehicle_id = vehicle_id
        super().__init__(
            f"Vehicle asset '{vehicle_id}' is already DECOMMISSIONED and cannot be modified"
        )


class InvalidZoneError(InventoryDomainError):
    """Se lanza cuando el identificador de zona es vacio o invalido."""

    def __init__(self, zone_id: str) -> None:
        self.zone_id = zone_id
        super().__init__("zone_id must be a non-empty string")
