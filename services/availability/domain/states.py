"""State Pattern para validar transiciones legales entre los 9 estados del vehiculo."""

from abc import ABC, abstractmethod

from services.availability.domain.enums import VehicleState
from services.availability.domain.exceptions import InvalidStateTransitionError


class VehicleLifecycleState(ABC):
    """Interfaz base del State Pattern para el ciclo de vida de un recurso."""

    @property
    @abstractmethod
    def state(self) -> VehicleState:
        """Estado del enumerado representado por esta clase concreta."""

    @property
    @abstractmethod
    def allowed_transitions(self) -> frozenset[VehicleState]:
        """Conjunto de estados destino permitidos desde el estado actual."""

    def is_reservable(self) -> bool:
        """Indica si un usuario final puede reservar el vehiculo en este estado."""
        return False

    def can_transition_to(self, target: VehicleState) -> bool:
        """Comprueba si la transicion hacia el estado destino es legal."""
        return target in self.allowed_transitions

    def validate_transition(self, target: VehicleState) -> None:
        """Valida la transicion o lanza InvalidStateTransitionError."""
        if not self.can_transition_to(target):
            raise InvalidStateTransitionError(self.state, target)


class AvailableState(VehicleLifecycleState):
    """Disponible para reserva o inicio directo de uso."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.AVAILABLE

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.RESERVED,
                VehicleState.IN_USE,
                VehicleState.LOW_BATTERY,
                VehicleState.WITHDRAWN,
                VehicleState.RETIRED,
            }
        )

    def is_reservable(self) -> bool:
        return True


class ReservedState(VehicleLifecycleState):
    """Reservado temporalmente por un usuario."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.RESERVED

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.AVAILABLE,
                VehicleState.IN_USE,
                VehicleState.WITHDRAWN,
                VehicleState.RETIRED,
            }
        )


class InUseState(VehicleLifecycleState):
    """En uso activo durante un viaje."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.IN_USE

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.AVAILABLE,
                VehicleState.LOW_BATTERY,
                VehicleState.WITHDRAWN,
            }
        )


class LowBatteryState(VehicleLifecycleState):
    """Disponible solo para mantenimiento o pendiente de retirada por bateria baja."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.LOW_BATTERY

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.WITHDRAWN,
                VehicleState.CHARGING,
                VehicleState.REPAIRING,
                VehicleState.RETIRED,
            }
        )


class WithdrawnState(VehicleLifecycleState):
    """Retirado de la via publica por mantenimiento u operaciones."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.WITHDRAWN

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.CHARGING,
                VehicleState.REPAIRING,
                VehicleState.READY_FOR_SERVICE,
                VehicleState.RETIRED,
            }
        )


class ChargingState(VehicleLifecycleState):
    """En proceso de recarga de bateria."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.CHARGING

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.READY_FOR_SERVICE,
                VehicleState.REPAIRING,
                VehicleState.WITHDRAWN,
                VehicleState.RETIRED,
            }
        )


class RepairingState(VehicleLifecycleState):
    """En proceso de reparacion o revision tecnica."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.REPAIRING

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.READY_FOR_SERVICE,
                VehicleState.CHARGING,
                VehicleState.WITHDRAWN,
                VehicleState.RETIRED,
            }
        )


class ReadyForServiceState(VehicleLifecycleState):
    """Listo para reincorporarse a la via publica."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.READY_FOR_SERVICE

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset(
            {
                VehicleState.AVAILABLE,
                VehicleState.WITHDRAWN,
                VehicleState.RETIRED,
            }
        )


class RetiredState(VehicleLifecycleState):
    """Dado de baja definitivamente (estado terminal)."""

    @property
    def state(self) -> VehicleState:
        return VehicleState.RETIRED

    @property
    def allowed_transitions(self) -> frozenset[VehicleState]:
        return frozenset()


_STATE_HANDLERS: dict[VehicleState, VehicleLifecycleState] = {
    VehicleState.AVAILABLE: AvailableState(),
    VehicleState.RESERVED: ReservedState(),
    VehicleState.IN_USE: InUseState(),
    VehicleState.LOW_BATTERY: LowBatteryState(),
    VehicleState.WITHDRAWN: WithdrawnState(),
    VehicleState.CHARGING: ChargingState(),
    VehicleState.REPAIRING: RepairingState(),
    VehicleState.READY_FOR_SERVICE: ReadyForServiceState(),
    VehicleState.RETIRED: RetiredState(),
}


def get_state_handler(state: VehicleState) -> VehicleLifecycleState:
    """Devuelve la instancia del State Pattern asociada a un VehicleState."""
    return _STATE_HANDLERS[state]
