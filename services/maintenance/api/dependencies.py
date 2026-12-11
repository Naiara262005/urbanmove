"""Inyeccion de dependencias FastAPI para el microservicio maintenance."""

from typing import Annotated

from fastapi import Depends, Request

from services.maintenance.application.ports import MaintenanceRepository
from services.maintenance.application.use_cases import (
    AssignMaintenanceOrder,
    CancelMaintenanceOrder,
    CompleteMaintenanceOrder,
    CreateMaintenanceOrder,
    GetMaintenanceOrder,
    ListMaintenanceOrders,
    StartMaintenanceWork,
    WithdrawVehicleForMaintenance,
)
from shared.events import EventFactory, EventPublisher


def get_repository(request: Request) -> MaintenanceRepository:
    """Obtiene el repositorio de ordenes de mantenimiento."""
    repository: MaintenanceRepository = request.app.state.repository
    return repository


def get_event_publisher(request: Request) -> EventPublisher:
    """Obtiene el publicador de eventos de dominio."""
    publisher: EventPublisher = request.app.state.event_publisher
    return publisher


def get_event_factory(request: Request) -> EventFactory:
    """Obtiene la factoria de eventos de dominio del servicio."""
    factory: EventFactory = request.app.state.event_factory
    return factory


def get_create_order_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
) -> CreateMaintenanceOrder:
    return CreateMaintenanceOrder(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
    )


def get_get_order_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
) -> GetMaintenanceOrder:
    return GetMaintenanceOrder(repository=repository)


def get_list_orders_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
) -> ListMaintenanceOrders:
    return ListMaintenanceOrders(repository=repository)


def get_assign_order_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
) -> AssignMaintenanceOrder:
    return AssignMaintenanceOrder(repository=repository)


def get_withdraw_order_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
) -> WithdrawVehicleForMaintenance:
    return WithdrawVehicleForMaintenance(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
    )


def get_start_work_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
) -> StartMaintenanceWork:
    return StartMaintenanceWork(repository=repository)


def get_complete_order_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
) -> CompleteMaintenanceOrder:
    return CompleteMaintenanceOrder(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
    )


def get_cancel_order_use_case(
    repository: Annotated[MaintenanceRepository, Depends(get_repository)],
) -> CancelMaintenanceOrder:
    return CancelMaintenanceOrder(repository=repository)
