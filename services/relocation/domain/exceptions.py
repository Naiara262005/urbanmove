"""Excepciones de negocio del microservicio relocation."""

from services.relocation.domain.enums import RelocationOrderStatus


class RelocationDomainError(Exception):
    """Excepcion base del dominio de recolocacion."""


class OrderNotFoundError(RelocationDomainError):
    """Se lanza cuando la orden de recolocacion solicitada no existe."""

    def __init__(self, order_id: str) -> None:
        self.order_id = order_id
        super().__init__(f"Relocation order '{order_id}' was not found")


class DuplicateOrderError(RelocationDomainError):
    """Se lanza si se intenta insertar una orden con un order_id ya existente."""

    def __init__(self, order_id: str) -> None:
        self.order_id = order_id
        super().__init__(f"Relocation order '{order_id}' already exists")


class InvalidOrderTransitionError(RelocationDomainError):
    """Se lanza cuando se intenta una transicion ilegal en el estado de la orden."""

    def __init__(
        self,
        current_status: RelocationOrderStatus,
        target_status: RelocationOrderStatus,
    ) -> None:
        self.current_status = current_status
        self.target_status = target_status
        super().__init__(
            f"Invalid relocation order transition from "
            f"{current_status.value} to {target_status.value}"
        )


class InvalidRelocationRouteError(RelocationDomainError):
    """Se lanza cuando la ruta o cantidad de una recolocacion es invalida."""
