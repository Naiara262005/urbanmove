"""Strategy Pattern para calcular y priorizar propuestas de recolocacion."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from services.relocation.domain.entities import RelocationProposal, ZoneDemandSnapshot
from services.relocation.domain.enums import RelocationStrategyName, VehicleType


class RelocationStrategy(ABC):
    """Interfaz base del Strategy Pattern para reglas de demanda y recolocacion."""

    @abstractmethod
    def propose(
        self,
        snapshots: Sequence[ZoneDemandSnapshot],
        vehicle_type: VehicleType,
    ) -> list[RelocationProposal]:
        """Genera propuestas priorizadas de traslado desde zonas con exceso a deficit."""


class ThresholdDemandStrategy(RelocationStrategy):
    """Regla oficial del enunciado: <3 disponibles y >10 demandas en la ultima hora.

    Empareja zonas en deficit con zonas que mantienen excedente por encima de
    ``surplus_floor``, priorizando las zonas con mayor brecha entre demanda y
    disponibilidad.
    """

    def __init__(
        self,
        *,
        min_available: int = 3,
        min_recent_demand: int = 10,
        surplus_floor: int = 5,
        target_after_relocation: int = 5,
    ) -> None:
        self._min_available = min_available
        self._min_recent_demand = min_recent_demand
        self._surplus_floor = surplus_floor
        self._target_after_relocation = target_after_relocation

    def propose(
        self,
        snapshots: Sequence[ZoneDemandSnapshot],
        vehicle_type: VehicleType,
    ) -> list[RelocationProposal]:
        deficit_zones = sorted(
            [
                snap
                for snap in snapshots
                if snap.available_vehicles < self._min_available
                and snap.recent_demand > self._min_recent_demand
            ],
            key=lambda s: (s.recent_demand - s.available_vehicles, s.recent_demand),
            reverse=True,
        )

        surplus_pool: list[list[object]] = sorted(
            [
                [snap.zone_id, snap.available_vehicles - self._surplus_floor]
                for snap in snapshots
                if snap.available_vehicles > self._surplus_floor
            ],
            key=lambda item: int(item[1]),  # type: ignore[arg-type]
            reverse=True,
        )

        proposals: list[RelocationProposal] = []
        for priority_idx, target in enumerate(deficit_zones, start=1):
            needed = max(1, self._target_after_relocation - target.available_vehicles)
            for donor in surplus_pool:
                if needed <= 0:
                    break
                donor_zone = str(donor[0])
                donor_surplus = int(donor[1])  # type: ignore[arg-type]
                if donor_zone == target.zone_id or donor_surplus <= 0:
                    continue
                move_qty = min(needed, donor_surplus)
                donor[1] = donor_surplus - move_qty
                needed -= move_qty
                proposals.append(
                    RelocationProposal(
                        source_zone_id=donor_zone,
                        target_zone_id=target.zone_id,
                        vehicle_type=vehicle_type,
                        quantity=move_qty,
                        priority=priority_idx,
                        reason=(
                            f"Deficit in {target.zone_id} "
                            f"(available={target.available_vehicles}, "
                            f"demand={target.recent_demand})"
                        ),
                    )
                )
        return proposals


class ProportionalDeficitStrategy(RelocationStrategy):
    """Estrategia alternativa basada en desviacion respecto a la capacidad objetivo."""

    def __init__(self, *, default_target_capacity: int = 6) -> None:
        self._default_target_capacity = default_target_capacity

    def propose(
        self,
        snapshots: Sequence[ZoneDemandSnapshot],
        vehicle_type: VehicleType,
    ) -> list[RelocationProposal]:
        def _target(snap: ZoneDemandSnapshot) -> int:
            return snap.target_capacity or self._default_target_capacity

        deficit_zones = sorted(
            [snap for snap in snapshots if snap.available_vehicles < _target(snap)],
            key=lambda s: (
                (_target(s) - s.available_vehicles) / _target(s),
                s.recent_demand,
            ),
            reverse=True,
        )

        surplus_pool: list[list[object]] = sorted(
            [
                [snap.zone_id, snap.available_vehicles - _target(snap)]
                for snap in snapshots
                if snap.available_vehicles > _target(snap)
            ],
            key=lambda item: int(item[1]),  # type: ignore[arg-type]
            reverse=True,
        )

        proposals: list[RelocationProposal] = []
        for priority_idx, target in enumerate(deficit_zones, start=1):
            needed = _target(target) - target.available_vehicles
            for donor in surplus_pool:
                if needed <= 0:
                    break
                donor_zone = str(donor[0])
                donor_surplus = int(donor[1])  # type: ignore[arg-type]
                if donor_zone == target.zone_id or donor_surplus <= 0:
                    continue
                move_qty = min(needed, donor_surplus)
                donor[1] = donor_surplus - move_qty
                needed -= move_qty
                proposals.append(
                    RelocationProposal(
                        source_zone_id=donor_zone,
                        target_zone_id=target.zone_id,
                        vehicle_type=vehicle_type,
                        quantity=move_qty,
                        priority=priority_idx,
                        reason=(
                            f"Proportional rebalance for {target.zone_id} "
                            f"(available={target.available_vehicles}, target={_target(target)})"
                        ),
                    )
                )
        return proposals


_STRATEGIES: dict[RelocationStrategyName, RelocationStrategy] = {
    RelocationStrategyName.THRESHOLD_DEMAND: ThresholdDemandStrategy(),
    RelocationStrategyName.PROPORTIONAL_DEFICIT: ProportionalDeficitStrategy(),
}


def get_relocation_strategy(name: RelocationStrategyName) -> RelocationStrategy:
    """Devuelve la estrategia del Strategy Pattern asociada al nombre indicado."""
    return _STRATEGIES[name]
