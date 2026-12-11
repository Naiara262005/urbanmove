"""Inyeccion de dependencias FastAPI para el microservicio availability."""

from typing import Annotated

from fastapi import Depends, Request

from services.availability.application.ports import AvailabilityRepository
from services.availability.application.use_cases import (
    GetVehicleAvailability,
    HandleLifecycleEvent,
    ListAvailableVehicles,
    RegisterVehicleAvailability,
    TransitionVehicleState,
    UpdateVehicleBattery,
)
from services.availability.infrastructure.config import AvailabilitySettings
from shared.events import EventFactory, EventPublisher
from shared.idempotency import ProcessedEventsStore


def get_settings(request: Request) -> AvailabilitySettings:
    """Obtiene los ajustes cargados en el estado de la aplicacion."""
    settings: AvailabilitySettings = request.app.state.settings
    return settings


def get_repository(request: Request) -> AvailabilityRepository:
    """Obtiene el repositorio de disponibilidad configurado."""
    repository: AvailabilityRepository = request.app.state.repository
    return repository


def get_event_publisher(request: Request) -> EventPublisher:
    """Obtiene el publicador de eventos de dominio."""
    publisher: EventPublisher = request.app.state.event_publisher
    return publisher


def get_event_factory(request: Request) -> EventFactory:
    """Obtiene la factoria de eventos de dominio del servicio."""
    factory: EventFactory = request.app.state.event_factory
    return factory


def get_processed_events_store(request: Request) -> ProcessedEventsStore:
    """Obtiene el almacen de eventos procesados para idempotencia."""
    store: ProcessedEventsStore = request.app.state.processed_events_store
    return store


def get_register_use_case(
    repository: Annotated[AvailabilityRepository, Depends(get_repository)],
) -> RegisterVehicleAvailability:
    return RegisterVehicleAvailability(repository=repository)


def get_get_vehicle_use_case(
    repository: Annotated[AvailabilityRepository, Depends(get_repository)],
) -> GetVehicleAvailability:
    return GetVehicleAvailability(repository=repository)


def get_list_vehicles_use_case(
    repository: Annotated[AvailabilityRepository, Depends(get_repository)],
) -> ListAvailableVehicles:
    return ListAvailableVehicles(repository=repository)


def get_transition_state_use_case(
    repository: Annotated[AvailabilityRepository, Depends(get_repository)],
) -> TransitionVehicleState:
    return TransitionVehicleState(repository=repository)


def get_update_battery_use_case(
    repository: Annotated[AvailabilityRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
    settings: Annotated[AvailabilitySettings, Depends(get_settings)],
) -> UpdateVehicleBattery:
    return UpdateVehicleBattery(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
        low_battery_threshold=settings.low_battery_threshold,
    )


def get_handle_event_use_case(
    repository: Annotated[AvailabilityRepository, Depends(get_repository)],
    processed_events_store: Annotated[ProcessedEventsStore, Depends(get_processed_events_store)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
    settings: Annotated[AvailabilitySettings, Depends(get_settings)],
) -> HandleLifecycleEvent:
    return HandleLifecycleEvent(
        repository=repository,
        processed_events_store=processed_events_store,
        event_publisher=event_publisher,
        event_factory=event_factory,
        low_battery_threshold=settings.low_battery_threshold,
    )
