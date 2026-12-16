"""Inyeccion de dependencias FastAPI para el microservicio relocation."""

from typing import Annotated

from fastapi import Depends, Request

from services.relocation.application.ports import RelocationRepository
from services.relocation.application.use_cases import (
    AssignRelocationOrder,
    CancelRelocationOrder,
    CompleteRelocationOrder,
    CreateRelocationOrder,
    GetRelocationOrder,
    HandleDemandHotspotEvent,
    ListRelocationOrders,
    PlanRelocationsFromDemand,
    StartRelocationOrder,
)
from shared.events import EventFactory, EventPublisher
from shared.idempotency import ProcessedEventsStore


def get_repository(request: Request) -> RelocationRepository:
    """Obtiene el repositorio de ordenes de recolocacion."""
    repository: RelocationRepository = request.app.state.repository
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
    """Obtiene el almacen de idempotencia por event_id."""
    store: ProcessedEventsStore = request.app.state.processed_events_store
    return store


def get_create_order_use_case(
    repository: Annotated[RelocationRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
) -> CreateRelocationOrder:
    return CreateRelocationOrder(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
    )


def get_get_order_use_case(
    repository: Annotated[RelocationRepository, Depends(get_repository)],
) -> GetRelocationOrder:
    return GetRelocationOrder(repository=repository)


def get_list_orders_use_case(
    repository: Annotated[RelocationRepository, Depends(get_repository)],
) -> ListRelocationOrders:
    return ListRelocationOrders(repository=repository)


def get_assign_order_use_case(
    repository: Annotated[RelocationRepository, Depends(get_repository)],
) -> AssignRelocationOrder:
    return AssignRelocationOrder(repository=repository)


def get_start_order_use_case(
    repository: Annotated[RelocationRepository, Depends(get_repository)],
) -> StartRelocationOrder:
    return StartRelocationOrder(repository=repository)


def get_complete_order_use_case(
    repository: Annotated[RelocationRepository, Depends(get_repository)],
    event_publisher: Annotated[EventPublisher, Depends(get_event_publisher)],
    event_factory: Annotated[EventFactory, Depends(get_event_factory)],
) -> CompleteRelocationOrder:
    return CompleteRelocationOrder(
        repository=repository,
        event_publisher=event_publisher,
        event_factory=event_factory,
    )


def get_cancel_order_use_case(
    repository: Annotated[RelocationRepository, Depends(get_repository)],
) -> CancelRelocationOrder:
    return CancelRelocationOrder(repository=repository)


def get_plan_relocations_use_case(
    create_order_use_case: Annotated[CreateRelocationOrder, Depends(get_create_order_use_case)],
) -> PlanRelocationsFromDemand:
    return PlanRelocationsFromDemand(create_order_use_case=create_order_use_case)


def get_handle_hotspot_use_case(
    processed_events_store: Annotated[ProcessedEventsStore, Depends(get_processed_events_store)],
    create_order_use_case: Annotated[CreateRelocationOrder, Depends(get_create_order_use_case)],
    plan_use_case: Annotated[PlanRelocationsFromDemand, Depends(get_plan_relocations_use_case)],
) -> HandleDemandHotspotEvent:
    return HandleDemandHotspotEvent(
        processed_events_store=processed_events_store,
        create_order_use_case=create_order_use_case,
        plan_use_case=plan_use_case,
    )
