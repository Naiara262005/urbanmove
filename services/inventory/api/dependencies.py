"""Inyeccion de dependencias FastAPI para el microservicio inventory."""

from typing import Annotated

from fastapi import Depends, Request

from services.inventory.application.ports import InventoryRepository
from services.inventory.application.use_cases import (
    GetVehicleAsset,
    ListVehicleAssets,
    RegisterVehicleAsset,
    UpdateAdministrativeStatus,
)
from shared.events import EventFactory, EventPublisher


def get_repository(request: Request) -> InventoryRepository:
    """Obtiene el repositorio de inventario configurado."""
    repository: InventoryRepository = request.app.state.repository
    return repository


def get_event_publisher(request: Request) -> EventPublisher:
    """Obtiene el publicador de eventos de dominio."""
    publisher: EventPublisher = request.app.state.event_publisher
    return publisher


def get_event_factory(request: Request) -> EventFactory:
    """Obtiene la factoria de eventos de dominio del servicio."""
    factory: EventFactory = request.app.state.event_factory
    return factory


def get_register_use_case(
    repository: Annotated[InventoryRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
) -> RegisterVehicleAsset:
    return RegisterVehicleAsset(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
    )


def get_get_asset_use_case(
    repository: Annotated[InventoryRepository, Depends(get_repository)],
) -> GetVehicleAsset:
    return GetVehicleAsset(repository=repository)


def get_list_assets_use_case(
    repository: Annotated[InventoryRepository, Depends(get_repository)],
) -> ListVehicleAssets:
    return ListVehicleAssets(repository=repository)


def get_update_status_use_case(
    repository: Annotated[InventoryRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
) -> UpdateAdministrativeStatus:
    return UpdateAdministrativeStatus(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
    )
