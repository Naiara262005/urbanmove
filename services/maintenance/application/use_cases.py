"""Casos de uso del microservicio maintenance (1 clase por operacion)."""

from services.maintenance.application.ports import MaintenanceRepository
from services.maintenance.domain.entities import MaintenanceOrder
from services.maintenance.domain.enums import (
    MaintenanceOrderStatus,
    MaintenanceTaskType,
)
from services.maintenance.domain.exceptions import OrderNotFoundError
from shared.events import EventFactory, EventPublisher, EventType


class CreateMaintenanceOrder:
    """Crea una orden de mantenimiento y publica MaintenanceOrderCreated."""

    def __init__(
        self,
        repository: MaintenanceRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory

    def execute(
        self,
        *,
        vehicle_id: str,
        task_type: MaintenanceTaskType,
        reason: str,
        zone_id: str,
        assigned_technician: str | None = None,
        notes: str | None = None,
    ) -> MaintenanceOrder:
        order = MaintenanceOrder(
            vehicle_id=vehicle_id,
            task_type=task_type,
            reason=reason,
            zone_id=zone_id,
            assigned_technician=assigned_technician,
            notes=notes,
        )
        self._repository.create(order)

        event = self._event_factory.create(
            event_type=EventType.MAINTENANCE_ORDER_CREATED,
            payload={
                "order_id": order.order_id,
                "vehicle_id": order.vehicle_id,
                "task_type": order.task_type.value,
                "reason": order.reason,
                "zone_id": order.zone_id,
                "status": order.status.value,
                "assigned_technician": order.assigned_technician,
            },
        )
        self._event_publisher.publish(event)
        return order


class GetMaintenanceOrder:
    """Obtiene una orden de mantenimiento por su identificador."""

    def __init__(self, repository: MaintenanceRepository) -> None:
        self._repository = repository

    def execute(self, order_id: str) -> MaintenanceOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)
        return order


class ListMaintenanceOrders:
    """Lista ordenes de mantenimiento con filtros opcionales."""

    def __init__(self, repository: MaintenanceRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        vehicle_id: str | None = None,
        status: MaintenanceOrderStatus | None = None,
        task_type: MaintenanceTaskType | None = None,
        assigned_technician: str | None = None,
    ) -> list[MaintenanceOrder]:
        return self._repository.list_orders(
            vehicle_id=vehicle_id.strip() if vehicle_id is not None else None,
            status=status,
            task_type=task_type,
            assigned_technician=(
                assigned_technician.strip() if assigned_technician is not None else None
            ),
        )


class AssignMaintenanceOrder:
    """Asigna un tecnico a una orden de mantenimiento activa."""

    def __init__(self, repository: MaintenanceRepository) -> None:
        self._repository = repository

    def execute(self, *, order_id: str, technician_id: str) -> MaintenanceOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)
        order.assign(technician_id)
        self._repository.save(order)
        return order


class WithdrawVehicleForMaintenance:
    """Retira un recurso de la via publica y publica VehicleWithdrawnForMaintenance."""

    def __init__(
        self,
        repository: MaintenanceRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory

    def execute(
        self,
        *,
        order_id: str,
        technician_id: str | None = None,
    ) -> MaintenanceOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)

        order.withdraw(technician_id=technician_id)
        self._repository.save(order)

        event = self._event_factory.create(
            event_type=EventType.VEHICLE_WITHDRAWN_FOR_MAINTENANCE,
            payload={
                "order_id": order.order_id,
                "vehicle_id": order.vehicle_id,
                "task_type": order.task_type.value,
                "zone_id": order.zone_id,
                "assigned_technician": order.assigned_technician,
            },
        )
        self._event_publisher.publish(event)
        return order


class StartMaintenanceWork:
    """Registra el inicio de recarga, reparacion o revision sobre un recurso retirado."""

    def __init__(self, repository: MaintenanceRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        order_id: str,
        task_type: MaintenanceTaskType | None = None,
        technician_id: str | None = None,
        notes: str | None = None,
    ) -> MaintenanceOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)

        order.start_work(task_type=task_type, technician_id=technician_id, notes=notes)
        self._repository.save(order)
        return order


class CompleteMaintenanceOrder:
    """Completa la orden, libera el bloqueo activo y publica VehicleReturnedToService."""

    def __init__(
        self,
        repository: MaintenanceRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory

    def execute(
        self,
        *,
        order_id: str,
        zone_id: str | None = None,
        battery_level: int | None = None,
        notes: str | None = None,
    ) -> MaintenanceOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)

        final_battery = order.complete(
            zone_id=zone_id,
            battery_level=battery_level,
            notes=notes,
        )
        self._repository.save(order)

        event = self._event_factory.create(
            event_type=EventType.VEHICLE_RETURNED_TO_SERVICE,
            payload={
                "order_id": order.order_id,
                "vehicle_id": order.vehicle_id,
                "task_type": order.task_type.value,
                "zone_id": order.zone_id,
                "battery_level": final_battery,
            },
        )
        self._event_publisher.publish(event)
        return order


class CancelMaintenanceOrder:
    """Cancela una orden abierta y libera el bloqueo activo del vehiculo."""

    def __init__(self, repository: MaintenanceRepository) -> None:
        self._repository = repository

    def execute(self, *, order_id: str, notes: str | None = None) -> MaintenanceOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)

        order.cancel(notes=notes)
        self._repository.save(order)
        return order
