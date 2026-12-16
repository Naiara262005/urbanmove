"""Casos de uso del microservicio relocation (1 clase por operacion)."""

from collections.abc import Sequence
from dataclasses import dataclass

from services.relocation.application.ports import RelocationRepository
from services.relocation.domain.entities import RelocationOrder, ZoneDemandSnapshot
from services.relocation.domain.enums import (
    RelocationOrderStatus,
    RelocationStrategyName,
    VehicleType,
)
from services.relocation.domain.exceptions import (
    OrderNotFoundError,
    RelocationDomainError,
)
from services.relocation.domain.strategies import get_relocation_strategy
from shared.events import DomainEvent, EventFactory, EventPublisher, EventType
from shared.idempotency import ProcessedEventsStore


class CreateRelocationOrder:
    """Crea una orden de recolocacion y publica RelocationOrderCreated."""

    def __init__(
        self,
        repository: RelocationRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory

    def execute(
        self,
        *,
        source_zone_id: str,
        target_zone_id: str,
        vehicle_type: VehicleType,
        quantity: int,
        reason: str,
        priority: int = 1,
        assigned_operator: str | None = None,
        notes: str | None = None,
        correlation_id: str | None = None,
    ) -> RelocationOrder:
        order = RelocationOrder(
            source_zone_id=source_zone_id,
            target_zone_id=target_zone_id,
            vehicle_type=vehicle_type,
            quantity=quantity,
            reason=reason,
            priority=priority,
            assigned_operator=assigned_operator,
            notes=notes,
        )
        self._repository.create(order)

        event = self._event_factory.create(
            event_type=EventType.RELOCATION_ORDER_CREATED,
            payload={
                "order_id": order.order_id,
                "source_zone_id": order.source_zone_id,
                "target_zone_id": order.target_zone_id,
                "vehicle_type": order.vehicle_type.value,
                "quantity": order.quantity,
                "priority": order.priority,
                "reason": order.reason,
                "status": order.status.value,
            },
            correlation_id=correlation_id,
        )
        self._event_publisher.publish(event)
        return order


class GetRelocationOrder:
    """Obtiene una orden de recolocacion por su identificador."""

    def __init__(self, repository: RelocationRepository) -> None:
        self._repository = repository

    def execute(self, order_id: str) -> RelocationOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)
        return order


class ListRelocationOrders:
    """Lista ordenes de recolocacion con filtros opcionales."""

    def __init__(self, repository: RelocationRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        status: RelocationOrderStatus | None = None,
        source_zone_id: str | None = None,
        target_zone_id: str | None = None,
        vehicle_type: VehicleType | None = None,
        assigned_operator: str | None = None,
    ) -> list[RelocationOrder]:
        return self._repository.list_orders(
            status=status,
            source_zone_id=source_zone_id.strip() if source_zone_id is not None else None,
            target_zone_id=target_zone_id.strip() if target_zone_id is not None else None,
            vehicle_type=vehicle_type,
            assigned_operator=(
                assigned_operator.strip() if assigned_operator is not None else None
            ),
        )


class AssignRelocationOrder:
    """Asigna un operador a una orden pendiente o ya asignada."""

    def __init__(self, repository: RelocationRepository) -> None:
        self._repository = repository

    def execute(self, *, order_id: str, operator_id: str) -> RelocationOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)
        order.assign(operator_id)
        self._repository.save(order)
        return order


class StartRelocationOrder:
    """Marca una orden como en curso (PENDING | ASSIGNED -> IN_PROGRESS)."""

    def __init__(self, repository: RelocationRepository) -> None:
        self._repository = repository

    def execute(
        self,
        *,
        order_id: str,
        operator_id: str | None = None,
        notes: str | None = None,
    ) -> RelocationOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)
        order.start(operator_id=operator_id, notes=notes)
        self._repository.save(order)
        return order


class CompleteRelocationOrder:
    """Marca una orden como completada y publica RelocationOrderCompleted."""

    def __init__(
        self,
        repository: RelocationRepository,
        event_publisher: EventPublisher,
        event_factory: EventFactory,
    ) -> None:
        self._repository = repository
        self._event_publisher = event_publisher
        self._event_factory = event_factory

    def execute(self, *, order_id: str, notes: str | None = None) -> RelocationOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)

        order.complete(notes=notes)
        self._repository.save(order)

        event = self._event_factory.create(
            event_type=EventType.RELOCATION_ORDER_COMPLETED,
            payload={
                "order_id": order.order_id,
                "source_zone_id": order.source_zone_id,
                "target_zone_id": order.target_zone_id,
                "vehicle_type": order.vehicle_type.value,
                "quantity": order.quantity,
                "assigned_operator": order.assigned_operator,
                "status": order.status.value,
                "completed_at": order.completed_at.isoformat() if order.completed_at else None,
            },
        )
        self._event_publisher.publish(event)
        return order


class CancelRelocationOrder:
    """Cancela una orden pendiente o asignada."""

    def __init__(self, repository: RelocationRepository) -> None:
        self._repository = repository

    def execute(self, *, order_id: str, notes: str | None = None) -> RelocationOrder:
        order = self._repository.get_by_id(order_id.strip())
        if order is None:
            raise OrderNotFoundError(order_id)
        order.cancel(notes=notes)
        self._repository.save(order)
        return order


class PlanRelocationsFromDemand:
    """Usa el Strategy Pattern para generar y persistir ordenes a partir de demanda."""

    def __init__(
        self,
        create_order_use_case: CreateRelocationOrder,
    ) -> None:
        self._create_order = create_order_use_case

    def execute(
        self,
        *,
        snapshots: Sequence[ZoneDemandSnapshot],
        vehicle_type: VehicleType,
        strategy_name: RelocationStrategyName = RelocationStrategyName.THRESHOLD_DEMAND,
        correlation_id: str | None = None,
    ) -> list[RelocationOrder]:
        strategy = get_relocation_strategy(strategy_name)
        proposals = strategy.propose(snapshots=snapshots, vehicle_type=vehicle_type)
        created: list[RelocationOrder] = []
        for proposal in proposals:
            order = self._create_order.execute(
                source_zone_id=proposal.source_zone_id,
                target_zone_id=proposal.target_zone_id,
                vehicle_type=proposal.vehicle_type,
                quantity=proposal.quantity,
                reason=proposal.reason,
                priority=proposal.priority,
                correlation_id=correlation_id,
            )
            created.append(order)
        return created


@dataclass(frozen=True)
class HotspotHandlingResult:
    """Resultado del procesamiento idempotente de DemandHotspotDetected."""

    processed: bool
    duplicate: bool
    created_order_ids: list[str]


class HandleDemandHotspotEvent:
    """Reacciona de forma idempotente a DemandHotspotDetected usando ProcessedEventsStore."""

    def __init__(
        self,
        processed_events_store: ProcessedEventsStore,
        create_order_use_case: CreateRelocationOrder,
        plan_use_case: PlanRelocationsFromDemand,
    ) -> None:
        self._processed_events_store = processed_events_store
        self._create_order = create_order_use_case
        self._plan_use_case = plan_use_case

    def execute(self, event: DomainEvent) -> HotspotHandlingResult:
        """Procesa el evento una sola vez por event_id; ignora duplicados sin error."""
        if self._processed_events_store.has_been_processed(event.event_id):
            return HotspotHandlingResult(processed=False, duplicate=True, created_order_ids=[])

        if event.event_type != EventType.DEMAND_HOTSPOT_DETECTED:
            self._processed_events_store.mark_as_processed(event.event_id)
            return HotspotHandlingResult(processed=False, duplicate=False, created_order_ids=[])

        payload = event.payload
        raw_type = str(payload.get("vehicle_type", VehicleType.BICYCLE.value)).upper()
        vehicle_type = VehicleType(raw_type)

        raw_zones = payload.get("zones")
        if isinstance(raw_zones, list) and raw_zones:
            snapshots = [
                ZoneDemandSnapshot(
                    zone_id=str(item["zone_id"]),
                    available_vehicles=int(item["available_vehicles"]),
                    recent_demand=int(item["recent_demand"]),
                    target_capacity=(
                        int(item["target_capacity"])
                        if item.get("target_capacity") is not None
                        else None
                    ),
                )
                for item in raw_zones
            ]
            raw_strategy = str(
                payload.get("strategy", RelocationStrategyName.THRESHOLD_DEMAND.value)
            ).upper()
            orders = self._plan_use_case.execute(
                snapshots=snapshots,
                vehicle_type=vehicle_type,
                strategy_name=RelocationStrategyName(raw_strategy),
                correlation_id=event.correlation_id,
            )
            self._processed_events_store.mark_as_processed(event.event_id)
            return HotspotHandlingResult(
                processed=True,
                duplicate=False,
                created_order_ids=[order.order_id for order in orders],
            )

        source_zone_id = str(payload.get("source_zone_id", "")).strip()
        target_zone_id = str(payload.get("target_zone_id") or payload.get("zone_id") or "").strip()
        if not source_zone_id or not target_zone_id:
            msg = (
                "DemandHotspotDetected requires either 'zones' or both "
                "'source_zone_id' and 'target_zone_id'"
            )
            raise RelocationDomainError(msg)

        quantity = int(payload.get("quantity", 3))
        priority = int(payload.get("priority", 1))
        reason = str(
            payload.get("reason") or f"Demand hotspot detected in {target_zone_id}"
        ).strip()
        order = self._create_order.execute(
            source_zone_id=source_zone_id,
            target_zone_id=target_zone_id,
            vehicle_type=vehicle_type,
            quantity=quantity,
            reason=reason,
            priority=priority,
            correlation_id=event.correlation_id,
        )
        self._processed_events_store.mark_as_processed(event.event_id)
        return HotspotHandlingResult(
            processed=True,
            duplicate=False,
            created_order_ids=[order.order_id],
        )
